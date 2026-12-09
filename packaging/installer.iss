; Установщик Lunacy Studio (Inno Setup 6). Собирает packaging/build_windows.py:
;   ISCC /DAppVersion=1.2.3 /DStage=<папка сборки> packaging\installer.iss
; Ставится в профиль пользователя без прав администратора. Профиль, макросы и «Мои видео» лежат в
; %APPDATA%\LunacyStudio и при обновлении и удалении не трогаются

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef Stage
  #define Stage "..\build\windows\stage"
#endif

[Setup]
AppId={{91D77452-B828-441D-92F4-8D8DC93E9FFF}
AppName=Lunacy Studio
AppVersion={#AppVersion}
AppVerName=Lunacy Studio {#AppVersion}
AppPublisher=Lunacy Studio (неофициальная программа)
DefaultDirName={localappdata}\Programs\LunacyStudio
DisableProgramGroupPage=yes
DisableDirPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=LunacyStudio-Setup-{#AppVersion}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\LunacyStudio.exe
UninstallDisplayName=Lunacy Studio
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.pyd
RestartApplications=no
ShowLanguageDialog=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName=Lunacy Studio

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ru.Autostart=Запускать вместе с Windows (значок в трее, без окна)
en.Autostart=Start with Windows (tray icon, no window)
ru.LaunchNow=Запустить Lunacy Studio
en.LaunchNow=Launch Lunacy Studio
ru.Extra=Дополнительно:
en.Extra=Additional:
ru.Busy=Lunacy Studio сейчас записывает данные в клавиатуру. Дождитесь конца записи и запустите это снова.
en.Busy=Lunacy Studio is writing to the keyboard right now. Wait until it finishes and run this again.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "autostart"; Description: "{cm:Autostart}"; GroupDescription: "{cm:Extra}"; Flags: unchecked

[InstallDelete]
; обновление начисто: старые файлы программы уходят, данные пользователя в %APPDATA% не трогаем
Type: filesandordirs; Name: "{app}\app"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Lunacy Studio"; Filename: "{app}\LunacyStudio.exe"
Name: "{autodesktop}\Lunacy Studio"; Filename: "{app}\LunacyStudio.exe"; Tasks: desktopicon

[Registry]
; та же строка, что собирает сама Studio (autostart.command), - переключатель в настройках ее узнает
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "LunacyStudio"; ValueData: """{app}\runtime\pythonw.exe"" -I ""{app}\app\studio\main.py"" --no-browser"; Tasks: autostart; Flags: uninsdeletevalue

[Run]
Filename: "{app}\LunacyStudio.exe"; Description: "{cm:LaunchNow}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\runtime"

[Code]
{ Попросить запущенную Studio закрыться, чтобы файлы не были заняты. False - отказала: идет запись в клавиатуру
  (код 2 от main.py). Запись оборвать нельзя, а [InstallDelete] обратно не вернешь, поэтому останавливаемся здесь }
function QuitStudio(const Flag: String): Boolean;
var
  Code: Integer;
  Exe: String;
begin
  Result := True;
  Exe := ExpandConstant('{app}\LunacyStudio.exe');
  if FileExists(Exe) and FileExists(ExpandConstant('{app}\app\studio\main.py')) then
    if Exec(Exe, Flag, '', SW_HIDE, ewWaitUntilTerminated, Code) then
      Result := Code <> 2;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  if QuitStudio('--quit') then
    Result := ''
  else
    Result := CustomMessage('Busy');
end;

function InitializeUninstall: Boolean;
begin
  Result := QuitStudio('--uninstall');
  if not Result then
    SuppressibleMsgBox(CustomMessage('Busy'), mbError, MB_OK, IDOK);
end;
