// Self-test for Kasa Bridge: load the plugin as VirtualDJ does, give it a pretend VirtualDJ, and ask it questions
// over 127.0.0.1 with and without the password. Exit code 0 means every check passed.
#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <shlobj.h>
#include <cstdio>
#include <cstring>
#include <string>

#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")

struct VdjCallbacks8
{
    virtual HRESULT SendCommand(const char *command) = 0;
    virtual HRESULT GetInfo(const char *command, double *result) = 0;
    virtual HRESULT GetStringInfo(const char *command, void *result, int size) = 0;
    virtual HRESULT DeclareParameter(void *, int, int, const char *, const char *, float) = 0;
    virtual HRESULT GetSongBuffer(int, int, short **) = 0;
};
struct VdjPluginInfo8 { const char *PluginName, *Author, *Description, *Version; HBITMAP Bitmap; DWORD Flags; };
class VdjPlugin8
{
public:
    virtual HRESULT __stdcall OnLoad() = 0;
    virtual HRESULT __stdcall OnGetPluginInfo(VdjPluginInfo8 *) = 0;
    virtual ULONG __stdcall Release() = 0;
    virtual ~VdjPlugin8() {}
    virtual HRESULT __stdcall OnParameter(int) = 0;
    virtual HRESULT __stdcall OnGetParameterString(int, char *, int) = 0;
    virtual HRESULT __stdcall OnGetUserInterface(void *) = 0;
    HINSTANCE hInstance;
    VdjCallbacks8 *cb;
};
static const GUID CLSID_VdjPlugin8 = {0xED8A8D87, 0xF4F9, 0x4DCD, {0xBD, 0x24, 0x29, 0x14, 0x12, 0xE9, 0x3B, 0x60}};
static const GUID IID_IVdjPluginBasic8 = {0xa1d90ea1, 0x4d0d, 0x42dd, {0xa4, 0xd0, 0xb8, 0xf3, 0x37, 0xb3, 0x21, 0xf1}};
static const GUID IID_IVdjPluginDsp8 = {0x7cfcf3f5, 0x6fb9, 0x434c, {0xb6, 0x03, 0xd7, 0x3a, 0x88, 0xf6, 0x72, 0x26}};

struct PretendVdj : VdjCallbacks8
{
    std::string lastCommand;
    HRESULT SendCommand(const char *command) override { lastCommand = command; return S_OK; }
    HRESULT GetInfo(const char *command, double *r) override
    {
        if (strcmp(command, "deck 1 loaded") == 0) { *r = 1; return S_OK; }
        if (strcmp(command, "deck 1 play") == 0) { *r = 0; return S_OK; }
        if (strcmp(command, "deck 1 pitch_lock") == 0) { *r = 0; return S_OK; }
        if (strcmp(command, "deck 1 leftcross") == 0) { *r = 1; return S_OK; }
        if (strcmp(command, "crossfader_disable") == 0) { *r = 0; return S_OK; }
        if (strcmp(command, "get_crossfader_result \"full\"") == 0) { *r = 0; return S_OK; }
        if (strcmp(command, "deck 2 get_bpm") == 0) { *r = 120.5; return S_OK; }
        return E_NOTIMPL;
    }
    HRESULT GetStringInfo(const char *command, void *result, int size) override
    {
        std::string answer = strcmp(command, "deck 1 get_title") == 0 ? "Jailer" : "";
        strncpy((char *)result, answer.c_str(), size);
        return S_OK;
    }
    HRESULT DeclareParameter(void *, int, int, const char *, const char *, float) override { return S_OK; }
    HRESULT GetSongBuffer(int, int, short **) override { return E_NOTIMPL; }
};

static std::string Ask(int port, const std::string &path, const std::string &token)
{
    SOCKET s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_port = htons((unsigned short)port);
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    if (connect(s, (sockaddr *)&a, sizeof(a)) != 0) { closesocket(s); return "CONNECT FAILED"; }
    std::string req = "GET " + path + " HTTP/1.1\r\nHost: 127.0.0.1\r\n";
    if (!token.empty()) req += "Authorization: Bearer " + token + "\r\n";
    req += "\r\n";
    send(s, req.c_str(), (int)req.size(), 0);
    std::string reply;
    char buf[1024];
    int n;
    while ((n = recv(s, buf, sizeof(buf), 0)) > 0) reply.append(buf, n);
    closesocket(s);
    return reply;
}

static int failures = 0;
static void Check(bool ok, const char *what)
{
    printf("%s: %s\n", ok ? "PASS" : "FAIL", what);
    if (!ok) failures++;
}

int main(int argc, char **argv)
{
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    HMODULE dll = LoadLibraryA(argc > 1 ? argv[1] : "KasaBridge.dll");
    Check(dll != nullptr, "the plugin loads");
    if (!dll) return 1;
    typedef HRESULT(__stdcall * Factory)(const GUID &, const GUID &, void **);
    auto factory = (Factory)GetProcAddress(dll, "DllGetClassObject");
    Check(factory != nullptr, "the plugin exports DllGetClassObject");
    VdjPlugin8 *plugin = nullptr;
    factory(CLSID_VdjPlugin8, IID_IVdjPluginBasic8, (void **)&plugin);
    Check(plugin != nullptr, "VirtualDJ's plugin class is created");
    if (!plugin) return 1;
    PretendVdj vdj;
    plugin->cb = &vdj;
    VdjPluginInfo8 info{};
    plugin->OnGetPluginInfo(&info);
    Check(info.PluginName && strcmp(info.PluginName, "Kasa Bridge") == 0, "the plugin names itself");
    plugin->OnLoad();

    wchar_t *base = nullptr;
    SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &base);
    std::wstring path = std::wstring(base) + L"\\KasaScreenReader\\vdj-bridge.txt";
    CoTaskMemFree(base);
    char text[256] = {0};
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, 0, nullptr);
    DWORD got = 0;
    if (h != INVALID_HANDLE_VALUE) { ReadFile(h, text, sizeof(text) - 1, &got, nullptr); CloseHandle(h); }
    int port = 0;
    char token[128] = {0};
    sscanf(text, "port=%d\r\ntoken=%127s", &port, token);
    Check(port > 0 && strlen(token) == 48, "the port and password are written down for Kasa");

    std::string answer = Ask(port, "/query?script=deck%201%20get_title", token);
    Check(answer.find("200 OK") != std::string::npos && answer.find("\r\n\r\nJailer") != std::string::npos,
          "a query is answered from VirtualDJ");
    Check(Ask(port, "/query?script=deck%201%20loaded", token).find("\r\n\r\ntrue") != std::string::npos,
          "boolean true is read through GetInfo when the string is empty");
    Check(Ask(port, "/query?script=deck%201%20play", token).find("\r\n\r\nfalse") != std::string::npos,
          "boolean false is distinguished from missing state");
    Check(Ask(port, "/query?script=deck%201%20is_audible", token).find("Content-Length: 0") != std::string::npos,
          "an unsupported boolean remains unknown");
    Check(Ask(port, "/query?script=deck%201%20pitch_lock", token).find("\r\n\r\nfalse") != std::string::npos,
          "pitch lock can be checked through the numeric fallback");
    Check(Ask(port, "/query?script=deck%201%20leftcross", token).find("\r\n\r\ntrue") != std::string::npos,
          "crossfader assignment can be checked");
    Check(Ask(port, "/query?script=crossfader_disable", token).find("\r\n\r\nfalse") != std::string::npos,
          "crossfader enabled state can be checked");
    Check(Ask(port, "/query?script=get_crossfader_result%20%22full%22", token).find("\r\n\r\n0") != std::string::npos,
          "numeric zero is not confused with an unsupported mixer query");
    Check(Ask(port, "/query?script=deck%202%20get_bpm", token).find("\r\n\r\n120.5") != std::string::npos,
          "BPM can be read from a numeric-only provider");
    Check(Ask(port, "/query?script=headphone_mix", token).find("Content-Length: 0") != std::string::npos,
          "an unknown numeric mixer query stays unknown");
    Check(Ask(port, "/query?script=deck%201%20get_artist", token).find("Content-Length: 0") != std::string::npos,
          "missing text does not become a numeric value");
    Check(Ask(port, "/query?script=deck%201%20get_title", "wrong").find("401") != std::string::npos,
          "a wrong password is refused");
    Check(Ask(port, "/query?script=deck%201%20get_title", "").find("401") != std::string::npos,
          "no password is refused");
    answer = Ask(port, "/execute?script=deck%201%20play", token);
    Check(answer.find("\r\n\r\ntrue") != std::string::npos && vdj.lastCommand == "deck 1 play",
          "a command reaches VirtualDJ");

    // VirtualDJ's free edition loads it as a sound effect (master effect slot); a second copy shares the server.
    VdjPlugin8 *effect = nullptr;
    factory(CLSID_VdjPlugin8, IID_IVdjPluginDsp8, (void **)&effect);
    Check(effect != nullptr, "the plugin also loads as a sound effect");
    if (effect)
    {
        PretendVdj vdj2;
        effect->cb = &vdj2;
        effect->OnLoad();
        Check(Ask(port, "/query?script=deck%201%20get_title", token).find("\r\n\r\nJailer") != std::string::npos,
              "a second copy keeps the same server and password");
        plugin->Release();
        plugin = effect;
        Check(Ask(port, "/query?script=deck%201%20get_title", token).find("200 OK") != std::string::npos,
              "closing one copy leaves the server answering through the other");
    }
    plugin->Release();
    Check(GetFileAttributesW(path.c_str()) == INVALID_FILE_ATTRIBUTES, "the password file is removed when VirtualDJ closes");
    Check(Ask(port, "/query?script=x", token) == "CONNECT FAILED", "nothing listens after VirtualDJ closes");
    printf(failures ? "Kasa Bridge self-test FAILED\n" : "Kasa Bridge self-test passed\n");
    return failures ? 1 : 0;
}
