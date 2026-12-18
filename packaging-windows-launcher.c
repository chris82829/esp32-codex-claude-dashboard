#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shellapi.h>
#include <wchar.h>
#include <stdio.h>
int WINAPI wWinMain(HINSTANCE h,HINSTANCE prev,LPWSTR ignored,int show){
    wchar_t folder[32768],python[32768],script[32768],command[32768];
    if(!GetModuleFileNameW(NULL,folder,32768))return 1;
    wchar_t *slash=wcsrchr(folder,L'\\');if(!slash)return 1;*slash=0;
    _snwprintf(python,32768,L"%ls\\runtime\\pythonw.exe",folder);
    _snwprintf(script,32768,L"%ls\\app.py",folder);
    if(GetFileAttributesW(python)==INVALID_FILE_ATTRIBUTES){MessageBoxW(NULL,L"Bitte den gesamten ZIP-Ordner entpacken.",L"ESP32 Codex Claude Dashboard",MB_OK|MB_ICONERROR);return 1;}
    int count=0;LPWSTR *args=CommandLineToArgvW(GetCommandLineW(),&count);
    _snwprintf(command,32768,L"\"%ls\" \"%ls\"%ls",python,script,(count>1&&wcscmp(args[1],L"--bridge")==0)?L" --bridge":L"");
    STARTUPINFOW si={0};si.cb=sizeof(si);PROCESS_INFORMATION pi={0};
    if(!CreateProcessW(python,command,NULL,NULL,FALSE,CREATE_NO_WINDOW,NULL,folder,&si,&pi)){MessageBoxW(NULL,L"Die App konnte nicht gestartet werden.",L"ESP32 Codex Claude Dashboard",MB_OK|MB_ICONERROR);return 1;}
    CloseHandle(pi.hThread);WaitForSingleObject(pi.hProcess,INFINITE);DWORD code=0;GetExitCodeProcess(pi.hProcess,&code);CloseHandle(pi.hProcess);if(args)LocalFree(args);return (int)code;
}
