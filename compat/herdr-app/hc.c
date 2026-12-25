/* Windows build of the hc shim: lets an unmodified herdr-app drive dactyl-core.
 * herdr-app looks for hc.exe and only accepts one whose `--version` starts with
 * "hc ". This answers that, maps HC_SESSION to DC_SESSION, and runs dactyl-core.exe
 * (DACTYL_CORE, else the file beside this one, else PATH) with the same arguments.
 * Build: zig cc -target x86_64-windows-gnu -O2 -municode -o hc.exe hc.c
 */
#include <windows.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

static const wchar_t *rest_of_command_line(const wchar_t *cl) {
    if (*cl == L'"') { cl++; while (*cl && *cl != L'"') cl++; if (*cl) cl++; }
    else while (*cl && *cl != L' ' && *cl != L'\t') cl++;
    while (*cl == L' ' || *cl == L'\t') cl++;
    return cl;
}

static int find_core(wchar_t *out, DWORD n) {
    DWORD len = GetEnvironmentVariableW(L"DACTYL_CORE", out, n);
    if (len > 0 && len < n) return 1;
    len = GetModuleFileNameW(NULL, out, n);
    if (len > 0 && len < n) {
        wchar_t *slash = wcsrchr(out, L'\\');
        if (slash) {
            wcscpy_s(slash + 1, n - (slash + 1 - out), L"dactyl-core.exe");
            if (GetFileAttributesW(out) != INVALID_FILE_ATTRIBUTES) return 1;
        }
    }
    // with no path given windows also looks in the current folder, which can be any repository
    static wchar_t path[32768];
    len = GetEnvironmentVariableW(L"PATH", path, 32768);
    return len > 0 && len < 32768 && SearchPathW(path, L"dactyl-core.exe", NULL, n, out, NULL) > 0;
}

int wmain(void) {
    wchar_t core[32768], tmp[8];
    if (!find_core(core, 32768)) { fputs("hc: dactyl-core.exe not found (set DACTYL_CORE)\n", stderr); return 127; }
    if (GetEnvironmentVariableW(L"HC_SESSION", tmp, 8) && !GetEnvironmentVariableW(L"DC_SESSION", tmp, 8)) {
        wchar_t session[1024];
        if (GetEnvironmentVariableW(L"HC_SESSION", session, 1024)) SetEnvironmentVariableW(L"DC_SESSION", session);
    }
    const wchar_t *args = rest_of_command_line(GetCommandLineW());
    int version = wcscmp(args, L"--version") == 0;

    size_t cap = wcslen(core) + wcslen(args) + 8;
    wchar_t *cmd = (wchar_t *)malloc(cap * sizeof(wchar_t));
    swprintf(cmd, cap, L"\"%ls\" %ls", core, args);

    STARTUPINFOW si = { sizeof si };
    PROCESS_INFORMATION pi;
    HANDLE rd = NULL, wr = NULL;
    if (version) {
        SECURITY_ATTRIBUTES sa = { sizeof sa, NULL, TRUE };
        CreatePipe(&rd, &wr, &sa, 0);
        SetHandleInformation(rd, HANDLE_FLAG_INHERIT, 0);
        si.dwFlags = STARTF_USESTDHANDLES;
        si.hStdOutput = wr;
        si.hStdError = GetStdHandle(STD_ERROR_HANDLE);
        si.hStdInput = GetStdHandle(STD_INPUT_HANDLE);
    }
    if (!CreateProcessW(core, cmd, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) {
        fprintf(stderr, "hc: cannot run %ls (error %lu)\n", core, GetLastError());
        return 127;
    }
    if (version) {
        CloseHandle(wr);
        char buf[256]; DWORD got, total = 0;
        while (total < sizeof buf - 1 && ReadFile(rd, buf + total, sizeof buf - 1 - total, &got, NULL) && got) total += got;
        buf[total] = 0;
        const char *v = buf;
        if (strncmp(v, "dcore ", 6) == 0) v += 6;
        printf("hc %s", v);
    }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD code = 1;
    GetExitCodeProcess(pi.hProcess, &code);
    return (int)code;
}
