; Instalador do ClipForge (Inno Setup 6). Gerado por installer\build.ps1.
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Stage
  #define Stage "build\stage"
#endif

[Setup]
AppId={{6E0B1F0C-3C53-4A0B-9F0E-5D2C7A1B8C44}
AppName=ClipForge
AppVersion={#AppVersion}
AppPublisher=ClipForge
DefaultDirName={localappdata}\Programs\ClipForge
DisableProgramGroupPage=yes
DisableDirPage=auto
; so para o usuario atual: nao pede senha de administrador
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputBaseFilename=ClipForge-Instalador-{#AppVersion}
SetupIconFile=desktop\clipforge.ico
UninstallDisplayIcon={app}\desktop\clipforge.ico
UninstallDisplayName=ClipForge
WizardStyle=modern
Compression=lzma2/normal
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
; o app e fechado pelo proprio instalador (ver [Code])
CloseApplications=no

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[InstallDelete]
; atualizacao: tira a versao anterior do programa (dados e modelos ficam em {localappdata}\ClipForge)
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\backend"
Type: filesandordirs; Name: "{app}\frontend\dist"
Type: filesandordirs; Name: "{app}\frontend\src"
Type: filesandordirs; Name: "{app}\desktop"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ClipForge"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\clipforge_desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\clipforge.ico"
Name: "{autodesktop}\ClipForge"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\clipforge_desktop.py"""; WorkingDir: "{app}"; IconFilename: "{app}\desktop\clipforge.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\desktop\clipforge_desktop.py"""; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,ClipForge}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; arquivos criados em uso (cache do Python, Chrome dos templates animados, motor de clonagem)
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\backend"
Type: filesandordirs; Name: "{app}\frontend"
Type: filesandordirs; Name: "{app}\engines"
Type: filesandordirs; Name: "{app}\desktop"

[Code]
function CloseRunningApp(): String;
var
  Code: Integer;
  Exe: String;
begin
  Result := '';
  Exe := ExpandConstant('{app}\python\pythonw.exe');
  if not FileExists(Exe) then
    Exit;
  if not Exec(Exe, '"' + ExpandConstant('{app}\desktop\clipforge_desktop.py') + '" --sair', '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Code := 1;
  if Code = 2 then
    Result := 'Há um vídeo em processamento no ClipForge. Espere terminar e tente de novo.'
  else if Code <> 0 then
    Result := 'Não consegui fechar o ClipForge. Clique com o botão direito no ícone perto do relógio, escolha Sair e tente de novo.';
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := CloseRunningApp();
end;

function InitializeUninstall(): Boolean;
var
  Msg: String;
begin
  Msg := CloseRunningApp();
  Result := Msg = '';
  if not Result then
    SuppressibleMsgBox(Msg, mbError, MB_OK, IDOK);
end;
