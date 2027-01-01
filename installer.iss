#ifndef Version
  #define Version "1.0.0"
#endif
[Setup]
AppId={{7E1B6C2A-5C4D-4F0B-9C6E-2A1D8E4F9B31}
AppName=NEXUS OPTIMIZER
AppVersion={#Version}
DefaultDirName={autopf}\NexusOptimizer
DefaultGroupName=NEXUS OPTIMIZER
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=output
OutputBaseFilename=NexusOptimizer-Setup
UninstallDisplayIcon={app}\NexusOptimizer.exe
#ifdef Sign
SignTool=sign
SignedUninstaller=yes
#endif
[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
[Tasks]
Name: "desktop"; Description: "Desktop-Symbol"
Name: "fps"; Description: "FPS-Messung erlauben (Gruppe Leistungsprotokollbenutzer, danach neu anmelden)"
[Files]
Source: "dist\NexusOptimizer\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
[Icons]
Name: "{group}\NEXUS OPTIMIZER"; Filename: "{app}\NexusOptimizer.exe"
Name: "{autodesktop}\NEXUS OPTIMIZER"; Filename: "{app}\NexusOptimizer.exe"; Tasks: desktop
[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Add-LocalGroupMember -SID S-1-5-32-559 -Member '{username}'"""; Flags: runhidden; Tasks: fps
Filename: "{app}\NexusOptimizer.exe"; Description: "Jetzt starten"; Flags: postinstall nowait skipifsilent runasoriginaluser
[UninstallRun]
Filename: "{app}\NexusOptimizer.exe"; Parameters: "--restore"; RunOnceId: "restore"
