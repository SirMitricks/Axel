; Установщик Axel (Inno Setup 7). Запускать через installer/build.py.
#ifndef AppVersion
  #error Запускайте через installer/build.py
#endif

[Setup]
AppId={{6B0B0C5E-6C0E-4D0B-9E57-2F4B1D7A9C31}
AppName=Axel
AppVersion={#AppVersion}
AppVerName=Axel {#AppLabel}
AppPublisher=Axel
AppPublisherURL=https://github.com/SirMitricks/Axel
VersionInfoVersion={#FileVersion}
; без прав администратора: программа ставится в профиль пользователя
PrivilegesRequired=lowest
DefaultDirName={autopf}\Axel
DisableProgramGroupPage=yes
DisableDirPage=auto
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
AppMutex=AxelVoiceAssistantInstalled
LicenseFile=voice-license.txt
SetupIconFile=..\assets\axel.ico
UninstallDisplayIcon={app}\Axel.exe
OutputDir=..\dist
OutputBaseFilename=AxelSetup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
ru.DeleteData=Удалить также настройки, заметки, напоминания и журналы Axel?
en.DeleteData=Also delete Axel settings, notes, reminders and logs?

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[InstallDelete]
; при обновлении не оставляем библиотеки прошлой версии
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\models"

[Files]
Source: "..\dist\Axel\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Axel"; Filename: "{app}\Axel.exe"; WorkingDir: "{app}"; AppUserModelID: "Axel.VoiceAssistant"
Name: "{autodesktop}\Axel"; Filename: "{app}\Axel.exe"; WorkingDir: "{app}"; Tasks: desktopicon; AppUserModelID: "Axel.VoiceAssistant"

[Run]
Filename: "{app}\Axel.exe"; Description: "{cm:LaunchProgram,Axel}"; Flags: nowait postinstall skipifsilent

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Command: String;
begin
  if CurUninstallStep <> usPostUninstall then
    exit;
  { автозапуск включается в настройках Axel; чужую запись (Axel из исходников) не трогаем }
  if RegQueryStringValue(HKCU, RunKey, 'Axel', Command) then
    if Pos(Lowercase(ExpandConstant('{app}\Axel.exe')), Lowercase(Command)) > 0 then
      RegDeleteValue(HKCU, RunKey, 'Axel');
  if not UninstallSilent then
    if MsgBox(CustomMessage('DeleteData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{localappdata}\Axel'), True, True, True);
end;
