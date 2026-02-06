#!/usr/bin/env python3
"""
Ferramenta para listar os arquivos que você possui no Google Drive e transferir
a propriedade para outro e-mail.
"""

import argparse
import csv
import logging
import msvcrt
import os
import pickle
import shutil
import sys
import webbrowser
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Generator, List, Optional

from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

SCOPES = [
    "https://www.googleapis.com/auth/drive",
    "https://www.googleapis.com/auth/drive.metadata.readonly",
]
DEFAULT_CREDENTIALS = Path("credentials.json")
DEFAULT_TOKEN = Path("token.pickle")
LOG_PATH = Path("transfer.log")

logger = logging.getLogger("drive-transfer")


def configure_logging(level: str) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=getattr(logging, level),
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8"), logging.StreamHandler()],
    )


def get_service(credentials_file: Path, token_file: Path):
    creds = None
    if token_file.exists():
        logger.debug("Carregando token em %s", token_file)
        with token_file.open("rb") as fd:
            creds = pickle.load(fd)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            logger.info("Iniciando fluxo OAuth usando %s", credentials_file)
            flow = InstalledAppFlow.from_client_secrets_file(str(credentials_file), SCOPES)
            force_manual = os.environ.get("OAUTH_MODE", "").lower() == "manual"
            if not force_manual:
                try:
                    creds = flow.run_local_server(port=0, timeout_seconds=120)
                except Exception:
                    logger.exception("Falha no fluxo OAuth via localhost")
                    creds = None

            if force_manual or not creds:
                if force_manual:
                    logger.info("OAuth em modo manual (OAUTH_MODE=manual)")
                print(
                    "Login manual: abra o link abaixo e conclua o login."
                )
                print(
                    "Se aparecer erro de localhost, isso e normal. Copie a URL final da barra "
                    "do navegador (ela contem code=) e cole aqui."
                )
                redirect_uris = []
                if isinstance(flow.client_config, dict):
                    redirect_uris = (
                        flow.client_config.get("installed", {}).get("redirect_uris")
                        or flow.client_config.get("web", {}).get("redirect_uris")
                        or []
                    )
                if redirect_uris:
                    flow.redirect_uri = redirect_uris[0]
                else:
                    flow.redirect_uri = "http://localhost"
                if flow.redirect_uri.startswith("http://"):
                    os.environ["OAUTHLIB_INSECURE_TRANSPORT"] = "1"
                    logger.info("OAUTHLIB_INSECURE_TRANSPORT=1 habilitado para redirect http")
                auth_url, _ = flow.authorization_url(prompt="consent")
                print(f"Acesse este link e conclua o login: {auth_url}")
                opened = webbrowser.open(auth_url)
                if not opened:
                    print("Nao foi possivel abrir o navegador automaticamente.")
                response = input("Cole aqui a URL final (com code=) ou apenas o codigo: ").strip()
                if not response:
                    logger.error("URL de autorizacao nao informada")
                    print("Autenticacao cancelada.")
                    sys.exit(1)
                try:
                    if response.startswith("http") or "code=" in response:
                        flow.fetch_token(authorization_response=response)
                    else:
                        flow.fetch_token(code=response)
                    creds = flow.credentials
                except Exception:
                    logger.exception("Falha no fluxo OAuth manual")
                    print(
                        "Falha ao autenticar. Verifique se a conta tem acesso ao app OAuth."
                    )
                    sys.exit(1)
        with token_file.open("wb") as fd:
            pickle.dump(creds, fd)
    return build("drive", "v3", credentials=creds)


def list_owned_files(service, query: str) -> Generator[dict, None, None]:
    page_token: Optional[str] = None
    while True:
        response = (
            service.files()
            .list(
                q=query,
                fields="nextPageToken, files(id, name, mimeType, owners(displayName, emailAddress))",
                pageSize=100,
                supportsAllDrives=False,
                pageToken=page_token,
            )
            .execute()
        )
        for file in response.get("files", []):
            yield file
        page_token = response.get("nextPageToken")
        if not page_token:
            break


def collect_owned_files(service, query: str, max_files: Optional[int]) -> List[dict]:
    files: List[dict] = []
    for file in list_owned_files(service, query):
        files.append(file)
        if max_files and len(files) >= max_files:
            break
    return files

@dataclass
class TransferRecord:
    file_id: str
    file_name: str
    owners: str
    status: str
    message: str
    timestamp: str


def transfer_ownership(service, file_id: str, new_owner: str, notify: bool) -> None:
    permission_body = {
        "type": "user",
        "role": "owner",
        "emailAddress": new_owner,
    }
    create_kwargs = {
        "fileId": file_id,
        "body": permission_body,
        "transferOwnership": True,
    }
    if notify:
        create_kwargs["sendNotificationEmail"] = True
    service.permissions().create(**create_kwargs).execute()


def list_permissions(service, file_id: str) -> List[dict]:
    response = (
        service.permissions()
        .list(fileId=file_id, fields="permissions(id, emailAddress, role)", supportsAllDrives=False)
        .execute()
    )
    return response.get("permissions", [])


def add_editor_permission(service, file_id: str, email: str, notify: bool) -> None:
    permission_body = {
        "type": "user",
        "role": "writer",
        "emailAddress": email,
    }
    service.permissions().create(
        fileId=file_id,
        body=permission_body,
        sendNotificationEmail=notify,
    ).execute()


def ensure_editors(
    service, file_id: str, editors: List[str], notify: bool, invalid_editors: Optional[set] = None
) -> None:
    if not editors:
        return
    if invalid_editors is None:
        invalid_editors = set()
    permissions = list_permissions(service, file_id)
    existing = {
        (p.get("emailAddress") or "").lower(): p.get("role") for p in permissions if p.get("emailAddress")
    }
    for email in editors:
        if email.lower() in invalid_editors:
            continue
        if existing.get(email.lower()) in {"owner", "writer"}:
            continue
        try:
            add_editor_permission(service, file_id, email, notify=notify)
            logger.info("Editor adicionado: %s", email)
        except HttpError:
            message = ""
            try:
                message = str(sys.exc_info()[1])
            except Exception:
                message = ""
            if "permission.emailAddress" in message and "invalid" in message:
                invalid_editors.add(email.lower())
                logger.warning(
                    "Editor invalido ou nao permitido. Ignorando nas proximas tentativas: %s",
                    email,
                )
            else:
                logger.exception("Falha ao adicionar editor %s", email)


def prompt_accept_all(count: Optional[int] = None, label: str = "arquivos") -> bool:
    if count is not None:
        answer = input(f"Deseja transferir todos os {count} {label}? [s/N]: ").strip().lower()
    else:
        answer = input("Deseja transferir todos os arquivos encontrados? [s/N]: ").strip().lower()
    return answer == "s"


def write_csv(records: List[TransferRecord], csv_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["file_id", "name", "owners", "status", "message", "timestamp"])
        for record in records:
            writer.writerow(
                [
                    record.file_id,
                    record.file_name,
                    record.owners,
                    record.status,
                    record.message,
                    record.timestamp,
                ]
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Transferência de propriedade do Drive arquivo a arquivo.")
    parser.add_argument("--new-owner", required=True, help="E-mail do novo proprietário")
    parser.add_argument(
        "--query",
        default="'me' in owners and trashed = false",
        help="Query do Drive para limitar os arquivos",
    )
    parser.add_argument(
        "--select",
        action="store_true",
        help="Listar e selecionar arquivos/pastas antes de transferir",
    )
    parser.add_argument("--dry-run", action="store_true", help="Somente listar arquivos, sem transferir")
    parser.add_argument(
        "--notify",
        action="store_true",
        help="Enviar e-mail de notificação para o novo dono",
    )
    parser.add_argument(
        "--editors",
        help="Lista de emails (separados por virgula) para garantir permissao de editor apos transferir",
    )
    parser.add_argument(
        "--prompt",
        action="store_true",
        help="Pedir confirmação antes de cada transferência",
    )
    parser.add_argument("--output", type=Path, help="CSV para exportar o relatório")
    parser.add_argument("--max-files", type=int, help="Limite máximo de arquivos a processar")
    parser.add_argument(
        "--credentials",
        type=Path,
        default=DEFAULT_CREDENTIALS,
        help="Arquivo client_secret.json gerado no Console do Google",
    )
    parser.add_argument(
        "--token",
        type=Path,
        default=DEFAULT_TOKEN,
        help="Arquivo onde o token OAuth será salvo",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Nível de log",
    )
    return parser.parse_args()


def parse_editors(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [email.strip() for email in raw.split(',') if email.strip()]

def format_owners(owners: List[dict]) -> str:
    return ", ".join(o.get("emailAddress") or o.get("displayName", "sem nome") for o in owners)


def is_folder(file: dict) -> bool:
    return file.get("mimeType") == "application/vnd.google-apps.folder"

def is_shared_with_user(service, file_id: str, email: str) -> bool:
    try:
        permissions = list_permissions(service, file_id)
    except HttpError:
        logger.exception("Falha ao listar permissoes de %s", file_id)
        return False
    target = email.lower()
    for perm in permissions:
        if (perm.get("emailAddress") or "").lower() == target:
            return True
    return False


def log_authenticated_user(service) -> Optional[str]:
    try:
        about = service.about().get(fields="user(emailAddress)").execute()
        email = (about.get("user") or {}).get("emailAddress")
        if email:
            logger.info("Usuario autenticado: %s", email)
            print(f"Usuario autenticado: {email}")
            return email
        else:
            logger.info("Usuario autenticado: nao identificado")
            return None
    except HttpError:
        logger.exception("Falha ao obter usuario autenticado")
        return None


def format_name_for_table(file: dict, width: int) -> str:
    prefix = "[PASTA] " if is_folder(file) else "[ARQUIVO] "
    name = file.get("name", "<sem nome>")
    full = f"{prefix}{name}"
    if len(full) > width:
        full = full[: max(0, width - 3)] + "..."
    return full.ljust(width)


def make_progress(prefix: str):
    last_len = 0

    def update(current: int, total: int) -> None:
        nonlocal last_len
        message = f"{prefix} {current}/{total}"
        pad = " " * max(0, last_len - len(message))
        sys.stdout.write("\r" + message + pad)
        sys.stdout.flush()
        last_len = len(message)
        if current >= total:
            sys.stdout.write("\n")

    return update


def prompt_selection(service, files: List[dict], new_owner: str) -> List[dict]:
    if not files:
        return []

    print("Preparando lista com status de compartilhamento...")
    max_name_len = 0
    for file in files:
        prefix = "[PASTA] " if is_folder(file) else "[ARQUIVO] "
        name = file.get("name", "<sem nome>")
        max_name_len = max(max_name_len, len(prefix + name))
    name_width = min(max(max_name_len, 20), 60)

    rows = []
    progress = make_progress("Checando compartilhamentos")
    total = len(files)
    for idx, file in enumerate(files, start=1):
        shared = is_shared_with_user(service, file["id"], new_owner)
        rows.append(
            {
                "file": file,
                "name": format_name_for_table(file, name_width),
                "shared": "SIM" if shared else "NAO",
            }
        )
        progress(idx, total)

    selected_indexes = checkbox_select(rows, name_width)
    if not selected_indexes:
        return []
    return [rows[i]["file"] for i in selected_indexes]


def checkbox_select(rows: List[dict], name_width: int) -> List[int]:
    total = len(rows)
    if total == 0:
        return []

    selected = set()
    cursor = 0  # 0 = selecionar todos, 1..total = itens
    top = 0

    def visible_height() -> int:
        size = shutil.get_terminal_size((120, 30))
        return max(6, size.lines - 6)

    def render() -> None:
        os.system("cls")
        print(
            "Use setas para navegar, ESPACO para marcar, ENTER para confirmar, A selecionar tudo, N limpar, Q sair."
        )
        header = f"{'':3}[ ] {'Nome'.ljust(name_width)} | Compartilhado com destino"
        print(header)
        height = visible_height()
        end = min(top + height, total + 1)
        all_selected = total > 0 and len(selected) == total
        for idx in range(top, end):
            pointer = ">" if idx == cursor else " "
            if idx == 0:
                checked = "x" if all_selected else " "
                name_col = "Selecionar todos".ljust(name_width)
                shared_col = "-"
            else:
                row = rows[idx - 1]
                checked = "x" if idx in selected else " "
                name_col = row["name"]
                shared_col = row["shared"]
            print(f"{pointer} [{checked}] {name_col} | {shared_col}")

    def move_cursor(delta: int) -> None:
        nonlocal cursor, top
        cursor = max(0, min(total, cursor + delta))
        height = visible_height()
        if cursor < top:
            top = cursor
        elif cursor >= top + height:
            top = max(0, cursor - height + 1)

    while True:
        render()
        key = msvcrt.getch()
        if key in (b"\x00", b"\xe0"):
            key2 = msvcrt.getch()
            if key2 == b"H":  # up
                move_cursor(-1)
            elif key2 == b"P":  # down
                move_cursor(1)
            elif key2 == b"I":  # page up
                move_cursor(-visible_height())
            elif key2 == b"Q":  # page down
                move_cursor(visible_height())
            elif key2 == b"G":  # home
                cursor = 0
                top = 0
            elif key2 == b"O":  # end
                cursor = total
                height = visible_height()
                top = max(0, total - height + 1)
            continue

        if key in (b"\r", b"\n"):
            return sorted(i - 1 for i in selected)
        if key in (b"q", b"Q", b"\x1b"):
            return []
        if key == b" ":
            if cursor == 0:
                if len(selected) == total:
                    selected.clear()
                else:
                    selected = set(range(1, total + 1))
            else:
                if cursor in selected:
                    selected.remove(cursor)
                else:
                    selected.add(cursor)
        if key in (b"a", b"A"):
            selected = set(range(1, total + 1))
        if key in (b"n", b"N"):
            selected.clear()

def main() -> None:
    args = parse_args()
    configure_logging(args.log_level)

    if not args.credentials.exists():
        logger.error("O arquivo %s não existe", args.credentials)
        sys.exit(1)

    service = get_service(args.credentials, args.token)
    auth_email = log_authenticated_user(service)

    records: List[TransferRecord] = []
    processed = 0
    editors = parse_editors(args.editors)
    invalid_editors: set = set()
    if auth_email:
        skip = {auth_email.lower(), args.new_owner.lower()}
        filtered = [email for email in editors if email.lower() not in skip]
        if len(filtered) != len(editors):
            logger.info("Editores filtrados (ja sao dono/usuario autenticado).")
        editors = filtered
    if not args.notify:
        logger.warning(
            "Google exige notificacao em transferencias de propriedade; emails podem ser enviados mesmo sem --notify."
        )
    files_iter = None
    if args.select:
        files = collect_owned_files(service, args.query, args.max_files)
        if not files:
            print("Nenhum arquivo encontrado.")
            return
        logger.info("Modo selecao: %s itens encontrados", len(files))
        selected_files = prompt_selection(service, files, args.new_owner)
        if not selected_files:
            print("Selecao cancelada.")
            return
        if args.prompt and not prompt_accept_all(len(selected_files), "arquivos selecionados"):
            print("Operacao cancelada.")
            return
        logger.info("Modo selecao: %s itens selecionados", len(selected_files))
        files_iter = iter(selected_files)
    else:
        if args.prompt and not prompt_accept_all():
            print("Operacao cancelada.")
            return
        files_iter = list_owned_files(service, args.query)


    for file in files_iter:
        if args.max_files and processed >= args.max_files:
            break
        owners = format_owners(file.get("owners", []))
        file_name = file.get("name", "<sem nome>")
        print(f"[{processed + 1}] {file_name} ({file['id']}) — {owners}")

        status = "pendente"
        message = "(dry run)" if args.dry_run else ""

        if not args.dry_run:
            try:
                transfer_ownership(service, file["id"], args.new_owner, notify=args.notify)
                ensure_editors(service, file["id"], editors, notify=args.notify, invalid_editors=invalid_editors)
                status = "sucesso"
                message = "convite enviado"
                logger.info("Transferido %s", file_name)
            except HttpError as exc:
                status = "erro"
                message = str(exc)
                logger.exception("Falha ao transferir %s", file_name)
        else:
            logger.info("Dry run: %s", file_name)

        records.append(
            TransferRecord(
                file_id=file["id"],
                file_name=file_name,
                owners=owners,
                status=status,
                message=message,
                timestamp=datetime.utcnow().isoformat(),
            )
        )
        processed += 1

    if args.output and records:
        write_csv(records, args.output)
        logger.info("Relatório gravado em %s", args.output)

    sucesso = sum(1 for r in records if r.status == "sucesso")
    erros = sum(1 for r in records if r.status == "erro")
    pulados = sum(1 for r in records if r.status == "pulado")

    print(
        f"Processados: {processed}; transferidos: {sucesso}; erros: {erros}; pulados: {pulados}"
    )


if __name__ == "__main__":
    try:
        main()
    except Exception:
        logger.exception("Erro inesperado na execucao")
        raise
