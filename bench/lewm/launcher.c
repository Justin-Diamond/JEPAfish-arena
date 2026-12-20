#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <process.h>
#include <wchar.h>
int main(void) {
    wchar_t dir[32768];
    DWORD n = GetModuleFileNameW(NULL, dir, 32768);
    if (!n || n >= 32768) return 1;
    wchar_t *slash = wcsrchr(dir, L'\\');
    if (!slash) return 1;
    *slash = 0;
    if (!SetCurrentDirectoryW(dir)) return 1;
    const wchar_t *py = L"..\\..\\.venv\\Scripts\\python.exe";
    return (int)_wspawnl(_P_WAIT, py, py, L"-I", L"-B", L"adapter.py", NULL);
}
