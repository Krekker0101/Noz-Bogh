Unicode True
ManifestDPIAware True
RequestExecutionLevel admin

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"

!ifndef APP_VERSION
  !define APP_VERSION "1.2.1"
!endif
!ifndef ESTIMATED_SIZE_KB
  !define ESTIMATED_SIZE_KB 125000
!endif

!define APP_ID "BogiNozPOS"
!define APP_NAME "Боғи Ноз POS"
!define APP_EXE "BogiNozPOS.exe"
!define APP_PUBLISHER "Боғи Ноз"
!define APP_REG_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\${APP_ID}"
!define APP_DATA_DIR "$CommonData\BogiNozPOS"
!define START_MENU_DIR "$SMPROGRAMS\Боғи Ноз POS"

Var MutexHandle
Var CommonData

Name "${APP_NAME}"
OutFile "dist\BogiNozPOS-${APP_VERSION}-Setup.exe"
InstallDir "C:\BogiNozPOS"
BrandingText "${APP_NAME}"
CRCCheck on
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ShowInstDetails nevershow
ShowUninstDetails nevershow

VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey /LANG=1049 "ProductName" "${APP_NAME}"
VIAddVersionKey /LANG=1049 "ProductVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1049 "CompanyName" "${APP_PUBLISHER}"
VIAddVersionKey /LANG=1049 "FileDescription" "Установщик ${APP_NAME}"
VIAddVersionKey /LANG=1049 "FileVersion" "${APP_VERSION}"
VIAddVersionKey /LANG=1049 "LegalCopyright" "© 2026 ${APP_PUBLISHER}"

!define MUI_ABORTWARNING
!define MUI_ICON "assets\app_icon.ico"
!define MUI_UNICON "assets\app_icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "Запустить ${APP_NAME}"
!define MUI_FINISHPAGE_LINK "Рабочие данные: ${APP_DATA_DIR}"
!define MUI_FINISHPAGE_LINK_LOCATION "${APP_DATA_DIR}"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "Russian"

Function .onInit
  System::Call 'kernel32::CreateMutexW(p0, i0, w "BogiNozPOS.Setup.8B68D43D") p.r1 ?e'
  Pop $0
  StrCpy $MutexHandle $1
  ${If} $0 = 183
    MessageBox MB_OK|MB_ICONEXCLAMATION "Установщик ${APP_NAME} уже запущен."
    Abort
  ${EndIf}
  ${If} ${RunningX64}
    SetRegView 64
  ${EndIf}
  ReadEnvStr $CommonData "ProgramData"
  ${If} $CommonData == ""
    ${GetRoot} "$WINDIR" $0
    StrCpy $CommonData "$0\ProgramData"
  ${EndIf}
  ReadRegStr $0 HKLM "${APP_REG_KEY}" "InstallLocation"
  IfFileExists "$0\.bogi-noz-install" use_existing default_location
  default_location:
    ${GetRoot} "$WINDIR" $0
    StrCpy $INSTDIR "$0\BogiNozPOS"
    Goto location_ready
  use_existing:
    StrCpy $INSTDIR $0
  location_ready:
  SetShellVarContext all
  Call EnsureAppClosed
FunctionEnd

Function .onVerifyInstDir
  ${GetRoot} "$INSTDIR" $0
  ${If} "$INSTDIR" == "$0"
    Abort
  ${EndIf}
FunctionEnd

Function EnsureAppClosed
  loop:
    FindWindow $0 "" "${APP_NAME}"
    ${If} $0 != 0
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION \
        "Закройте ${APP_NAME} перед продолжением установки." \
        IDRETRY loop IDCANCEL cancel
    ${EndIf}
    Return
  cancel:
    Abort
FunctionEnd

Section "Программа" SecMain
  SectionIn RO
  SetShellVarContext all
  SetOutPath "$INSTDIR"
  File /r "build\installer_payload\*"

  FileOpen $0 "$INSTDIR\.bogi-noz-install" w
  FileWrite $0 "${APP_ID} ${APP_VERSION}"
  FileClose $0

  CreateDirectory "${APP_DATA_DIR}"
  CreateDirectory "${APP_DATA_DIR}\backups"
  CreateDirectory "${APP_DATA_DIR}\branding"
  nsExec::ExecToLog '"$SYSDIR\icacls.exe" "${APP_DATA_DIR}" /inheritance:e /grant *S-1-5-32-545:(OI)(CI)M /T /C /Q'

  CreateDirectory "${START_MENU_DIR}"
  CreateShortCut "$DESKTOP\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"
  CreateShortCut "${START_MENU_DIR}\${APP_NAME}.lnk" "$INSTDIR\${APP_EXE}"

  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "${START_MENU_DIR}\Удалить ${APP_NAME}.lnk" "$INSTDIR\Uninstall.exe"

  WriteRegStr HKLM "${APP_REG_KEY}" "DisplayName" "${APP_NAME}"
  WriteRegStr HKLM "${APP_REG_KEY}" "DisplayVersion" "${APP_VERSION}"
  WriteRegStr HKLM "${APP_REG_KEY}" "Publisher" "${APP_PUBLISHER}"
  WriteRegStr HKLM "${APP_REG_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
  WriteRegStr HKLM "${APP_REG_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${APP_REG_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${APP_REG_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${APP_REG_KEY}" "EstimatedSize" ${ESTIMATED_SIZE_KB}
  WriteRegDWORD HKLM "${APP_REG_KEY}" "NoModify" 1
  WriteRegDWORD HKLM "${APP_REG_KEY}" "NoRepair" 1
SectionEnd

Function un.onInit
  ${If} ${RunningX64}
    SetRegView 64
  ${EndIf}
  ReadEnvStr $CommonData "ProgramData"
  ${If} $CommonData == ""
    ${GetRoot} "$WINDIR" $0
    StrCpy $CommonData "$0\ProgramData"
  ${EndIf}
  SetShellVarContext all
  FindWindow $0 "" "${APP_NAME}"
  ${If} $0 != 0
    MessageBox MB_OK|MB_ICONEXCLAMATION "Сначала закройте ${APP_NAME}, затем повторите удаление."
    Abort
  ${EndIf}
FunctionEnd

Section "Uninstall"
  SetShellVarContext all
  Delete "$DESKTOP\${APP_NAME}.lnk"
  Delete "${START_MENU_DIR}\${APP_NAME}.lnk"
  Delete "${START_MENU_DIR}\Удалить ${APP_NAME}.lnk"
  RMDir "${START_MENU_DIR}"
  DeleteRegKey HKLM "${APP_REG_KEY}"

  IfFileExists "$INSTDIR\.bogi-noz-install" safe_remove unsafe_remove
  safe_remove:
    Delete "$INSTDIR\.bogi-noz-install"
    RMDir /r "$INSTDIR"
    Goto remove_done
  unsafe_remove:
    MessageBox MB_OK|MB_ICONEXCLAMATION \
      "Каталог программы не удалён: отсутствует защитная метка установки.$\r$\n$INSTDIR"
  remove_done:
    MessageBox MB_OK|MB_ICONINFORMATION \
      "${APP_NAME} удалён.$\r$\n$\r$\nРабочая база и резервные копии сохранены в:$\r$\n${APP_DATA_DIR}"
SectionEnd
