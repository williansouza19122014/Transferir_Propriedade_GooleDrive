@echo off
setlocal EnableDelayedExpansion

cd /d "%~dp0"

set "RUN_LOG=bat.log"
set "TS="
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyy-MM-dd_HH:mm:ss"') do set "TS=%%i"
if "%TS%"=="" set "TS=%DATE% %TIME%"
>> "%RUN_LOG%" echo ==== %TS% (inicio) ====
echo Log: %RUN_LOG%
>> "%RUN_LOG%" echo CWD=%CD%

set "OAUTH_MODE=manual"
>> "%RUN_LOG%" echo OAUTH_MODE=%OAUTH_MODE%
set "OAUTHLIB_INSECURE_TRANSPORT=1"
>> "%RUN_LOG%" echo OAUTHLIB_INSECURE_TRANSPORT=%OAUTHLIB_INSECURE_TRANSPORT%

set "RUNNER="
if exist "transfer_drive_ownership.exe" set "RUNNER=transfer_drive_ownership.exe"
if "%RUNNER%"=="" if exist "dist\\transfer_drive_ownership.exe" set "RUNNER=dist\\transfer_drive_ownership.exe"
if "%RUNNER%"=="" if exist "transfer_drive_ownership.py" set "RUNNER=python"

if "%RUNNER%"=="" (
  echo ERRO: nao encontrei transfer_drive_ownership.exe nem transfer_drive_ownership.py.
  >> "%RUN_LOG%" echo ERRO: nenhum executavel ou script encontrado
  pause
  exit /b 1
)

if not exist "credentials.json" (
  echo AVISO: credentials.json nao encontrado na pasta.
  echo Coloque o arquivo aqui ou use o argumento --credentials no script.
  >> "%RUN_LOG%" echo AVISO: credentials.json nao encontrado
)

if exist "token.pickle" (
  if not exist "tokens" mkdir "tokens"
  for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%i"
  move /y "token.pickle" "tokens\\token_prev_!TS!.pickle" >nul
  echo Token anterior movido para a pasta tokens.
  >> "%RUN_LOG%" echo Token anterior movido para tokens\\token_prev_!TS!.pickle
) else (
  >> "%RUN_LOG%" echo Nenhum token existente para mover
)

if "%RUNNER%"=="python" (
  where python >nul 2>nul
  if errorlevel 1 (
    echo ERRO: python nao encontrado no PATH.
    >> "%RUN_LOG%" echo ERRO: python nao encontrado no PATH
    pause
    exit /b 1
  )
)

set "NEW_OWNER="
set /p NEW_OWNER=Digite o email do novo dono: 
>> "%RUN_LOG%" echo PROMPT new-owner ok
if "%NEW_OWNER%"=="" (
  echo ERRO: email nao informado.
  >> "%RUN_LOG%" echo ERRO: email nao informado
  pause
  exit /b 1
)

set "EDITORS="
set /p EDITORS=Digite emails de editores (separados por virgula) ou Enter para nenhum: 
>> "%RUN_LOG%" echo PROMPT editors ok
set "EDITORS_FLAG="
if not "%EDITORS%"=="" set "EDITORS_FLAG=--editors \"%EDITORS%\""

set "DRY_FLAG=--dry-run"
set "MODE="
set /p MODE=Digite 1 para listar (dry-run) ou 2 para transferir: 
>> "%RUN_LOG%" echo PROMPT mode ok
if "%MODE%"=="2" set "DRY_FLAG="

set "SELECT_FLAG="
set "SELECT="
set /p SELECT=Listar e selecionar arquivos/pastas antes? (s/n): 
>> "%RUN_LOG%" echo PROMPT select ok
if /I "%SELECT%"=="s" set "SELECT_FLAG=--select"

set "PROMPT_FLAG="
set "PROMPT="
set /p PROMPT=Confirmar transferencia de todos os arquivos? (s/n): 
>> "%RUN_LOG%" echo PROMPT prompt ok
if /I "%PROMPT%"=="s" set "PROMPT_FLAG=--prompt"

set "NOTIFY_FLAG="
set "NOTIFY="
set /p NOTIFY=Enviar email de notificacao? (s/n): 
>> "%RUN_LOG%" echo PROMPT notify ok
if /I "%NOTIFY%"=="s" set "NOTIFY_FLAG=--notify"

set "OUTPUT_FLAG="
set "OUTPUT_PATH="
set "CSV="
set /p CSV=Gerar CSV de relatorio? s/n: 
>> "%RUN_LOG%" echo PROMPT csv ok
if /I "%CSV%"=="s" (
  set "CSV_PATH="
  set /p CSV_PATH=Nome do arquivo CSV ex: relatorio.csv: 
  >> "%RUN_LOG%" echo PROMPT csv_path ok
  if not "%CSV_PATH%"=="" (
    set "OUTPUT_FLAG=--output"
    set "OUTPUT_PATH=%CSV_PATH%"
  )
)

>> "%RUN_LOG%" echo NEW_OWNER=%NEW_OWNER%
>> "%RUN_LOG%" echo EDITORS=%EDITORS%
>> "%RUN_LOG%" echo MODE=%MODE% SELECT=%SELECT% PROMPT=%PROMPT% NOTIFY=%NOTIFY% CSV=%CSV%
>> "%RUN_LOG%" echo CSV_PATH=%CSV_PATH%
>> "%RUN_LOG%" echo OUTPUT_PATH=%OUTPUT_PATH%
>> "%RUN_LOG%" echo --- SAIDA DO SCRIPT ---

echo.
echo Executando...
set "INTERACTIVE_OUTPUT=0"
if /I "%SELECT%"=="s" set "INTERACTIVE_OUTPUT=1"
if /I "%OAUTH_MODE%"=="manual" set "INTERACTIVE_OUTPUT=1"

set "CMD_PREFIX="
if "%RUNNER%"=="python" set "CMD_PREFIX=python transfer_drive_ownership.py"
if not "%RUNNER%"=="python" set "CMD_PREFIX=%RUNNER%"

if "%INTERACTIVE_OUTPUT%"=="1" (
  >> "%RUN_LOG%" echo OBS: modo selecao ativo, saida no console.
  if not "%OUTPUT_PATH%"=="" (
    %CMD_PREFIX% --new-owner "%NEW_OWNER%" %DRY_FLAG% %SELECT_FLAG% %PROMPT_FLAG% %NOTIFY_FLAG% %OUTPUT_FLAG% "%OUTPUT_PATH%" %EDITORS_FLAG%
  ) else (
    %CMD_PREFIX% --new-owner "%NEW_OWNER%" %DRY_FLAG% %SELECT_FLAG% %PROMPT_FLAG% %NOTIFY_FLAG% %OUTPUT_FLAG% %EDITORS_FLAG%
  )
) else (
  if not "%OUTPUT_PATH%"=="" (
    %CMD_PREFIX% --new-owner "%NEW_OWNER%" %DRY_FLAG% %SELECT_FLAG% %PROMPT_FLAG% %NOTIFY_FLAG% %OUTPUT_FLAG% "%OUTPUT_PATH%" %EDITORS_FLAG% >> "%RUN_LOG%" 2>&1
  ) else (
    %CMD_PREFIX% --new-owner "%NEW_OWNER%" %DRY_FLAG% %SELECT_FLAG% %PROMPT_FLAG% %NOTIFY_FLAG% %OUTPUT_FLAG% %EDITORS_FLAG% >> "%RUN_LOG%" 2>&1
  )
)
set "EXIT_CODE=%ERRORLEVEL%"
>> "%RUN_LOG%" echo EXIT_CODE=%EXIT_CODE%
if not "%EXIT_CODE%"=="0" (
  echo ERRO: o script terminou com falha. Verifique transfer.log.
)
echo.
if exist "token.pickle" (
  if not exist "tokens" mkdir "tokens"
  for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "TS=%%i"
  move /y "token.pickle" "tokens\\token_!TS!.pickle" >nul
  echo Token movido para a pasta tokens.
)

set "ARCHIVE_BASE=Transferencias Executadas"
for /f %%i in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd_HHmmss"') do set "ARCH_TS=%%i"
set "ARCHIVE_DIR=%ARCHIVE_BASE%\\%ARCH_TS%"
if not exist "%ARCHIVE_BASE%" mkdir "%ARCHIVE_BASE%"
if not exist "%ARCHIVE_DIR%" mkdir "%ARCHIVE_DIR%"

if exist "transfer.log" move /y "transfer.log" "%ARCHIVE_DIR%\\transfer.log" >nul
if exist "bat.log" move /y "bat.log" "%ARCHIVE_DIR%\\bat.log" >nul
if exist "tokens" move /y "tokens" "%ARCHIVE_DIR%\\tokens" >nul
if exist "__pycache__" move /y "__pycache__" "%ARCHIVE_DIR%\\__pycache__" >nul
if not "%OUTPUT_PATH%"=="" if exist "%OUTPUT_PATH%" move /y "%OUTPUT_PATH%" "%ARCHIVE_DIR%" >nul

echo Arquivos movidos para "%ARCHIVE_DIR%".
pause
