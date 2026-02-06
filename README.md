# Transferência de Propriedade do Google Drive

Este repositório oferece um **sistema completo** em Python para listar os arquivos que você ainda possui no Google Drive (aguardando sem estar em um Google Drive compartilhado) e transferir cada um deles, manualmente ou em lote, para outro endereço de e-mail.

## Principais funcionalidades

- autenticação com OAuth 2.0 (client secret + token persistido);
- listagem via query (`'me' in owners and trashed = false` por padrão);
- selecao por checklist (`--select`) com status de compartilhamento com o destino;
- confirmação por arquivo (`--prompt`), execução em modo `--dry-run` e envio de notificações (`--notify`);
- geração de relatório CSV com detalhes de cada operação;
- logs contínuos em `transfer.log` com níveis configuráveis.

## Pré-requisitos

1. **Ativar a API do Google Drive**
   - Console do Google Cloud → criar projeto → habilitar **Google Drive API**.
2. **Credenciais OAuth**
   - Crie um OAuth Client ID (aplicativo de desktop) e baixe o `credentials.json`.
   - Coloque-o na raiz do projeto ou use `--credentials CAMINHO`.
3. **Instalar dependências**
   ```bash
   python -m pip install -r requirements.txt
   ```

## Como usar

1. **Modo de verificação**
   ```bash
   python transfer_drive_ownership.py --new-owner destino@example.com --dry-run
   ```
   - lista os arquivos e gera o `token.pickle` no primeiro uso (abrirá navegador para OAuth).
2. **Transferência real**
   ```bash
   python transfer_drive_ownership.py --new-owner destino@example.com --notify
   ```
   - envie `--prompt` para confirmar todos antes de transferir.
   - use `--select` para escolher via checklist antes de transferir.
   - use `--output relatorio.csv` para exportar o log de cada arquivo.
   - limite o volume com `--max-files 50`.

### Exemplos avançados

- Transferir apenas Planilhas:
  ```bash
  python transfer_drive_ownership.py --new-owner destino@example.com --query "mimeType='application/vnd.google-apps.spreadsheet' and 'me' in owners"
  ```
- Fazer confirmação manual e exportar resultado:
  ```bash
  python transfer_drive_ownership.py --new-owner destino@example.com --prompt --output relatorio.csv
  ```

## Considerações importantes

- O novo proprietário precisa aceitar o convite (especialmente se for conta @gmail.com ou fora do Workspace).
- Apenas arquivos em **Meu Drive** podem ter propriedade transferida via API.
- Se ocorrerem erros (domínio diferente, limites etc.), eles aparecerão no console, no log e no CSV gerado.

## Próximos passos

1. Revise as permissões no console (escopos `drive` e `drive.metadata.readonly`).
2. Execute primeiro com `--dry-run`.
3. Quando pronto, rode sem `--dry-run` e confirme por e-mail que o novo dono aceitou.


## Executavel

Para gerar o executavel (Windows):

```bash
python -m pip install pyinstaller
pyinstaller --noconfirm --onefile --name transfer_drive_ownership transfer_drive_ownership.py
```

O executavel fica em `dist/transfer_drive_ownership.exe`.

Para rodar sem Python, copie o `.exe` e o `credentials.json` para a mesma pasta e use o `executar_transferencia.bat`.
