// Kasa Bridge for VirtualDJ
//
// VirtualDJ draws its whole screen itself, so no screen reader can read it. VirtualDJ's own Network Control
// plugin lets a screen reader ask it questions, but it needs a Pro licence. This small plugin does the same for
// every edition: VirtualDJ loads it from Plugins64\AutoStart, and it answers Kasa's VDJScript queries
// ("deck 1 get_title") on 127.0.0.1 only, with a random password that only programs of this Windows user can read
// (it is written to %LOCALAPPDATA%\KasaScreenReader\vdj-bridge.txt). It uses the same /query and /execute
// addresses as Network Control, so Kasa talks to both the same way.
//
// Only the plugin interface that VirtualDJ calls is declared here (the layout of its plugin ABI, version 8).

#define WIN32_LEAN_AND_MEAN
#include <winsock2.h>
#include <ws2tcpip.h>
#include <windows.h>
#include <bcrypt.h>
#include <shlobj.h>
#include <string>
#include <thread>
#include <atomic>
#include <cstring>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <mutex>
#include <vector>
#include <algorithm>

#pragma comment(lib, "ws2_32.lib")
#pragma comment(lib, "bcrypt.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "ole32.lib")

// ---------------------------------------------------------------- VirtualDJ plugin ABI (v8)
struct VdjCallbacks8
{
    virtual HRESULT SendCommand(const char *command) = 0;
    virtual HRESULT GetInfo(const char *command, double *result) = 0;
    virtual HRESULT GetStringInfo(const char *command, void *result, int size) = 0;
    virtual HRESULT DeclareParameter(void *parameter, int type, int id, const char *name, const char *shortName,
                                     float defaultValue) = 0;
    virtual HRESULT GetSongBuffer(int pos, int nb, short **buffer) = 0;
};

struct VdjPluginInfo8
{
    const char *PluginName;
    const char *Author;
    const char *Description;
    const char *Version;
    HBITMAP Bitmap;
    DWORD Flags;
};

class VdjPlugin8
{
public:
    virtual HRESULT __stdcall OnLoad() { return S_OK; }
    virtual HRESULT __stdcall OnGetPluginInfo(VdjPluginInfo8 *) { return E_NOTIMPL; }
    virtual ULONG __stdcall Release() { delete this; return S_OK; }
    virtual ~VdjPlugin8() {}
    virtual HRESULT __stdcall OnParameter(int) { return S_OK; }
    virtual HRESULT __stdcall OnGetParameterString(int, char *, int) { return E_NOTIMPL; }
    virtual HRESULT __stdcall OnGetUserInterface(void *) { return E_NOTIMPL; }
    HINSTANCE hInstance = nullptr;
    VdjCallbacks8 *cb = nullptr;
};

// A sound effect (vdjDsp8.h): VirtualDJ's free edition loads plugins only from SoundEffect, and loads the ones in
// its master effect slots when it starts. Kasa Bridge passes the sound through untouched.
class VdjPluginDsp8 : public VdjPlugin8
{
public:
    virtual HRESULT __stdcall OnStart() { return S_OK; }
    virtual HRESULT __stdcall OnStop() { return S_OK; }
    virtual HRESULT __stdcall OnProcessSamples(float *buffer, int nb) = 0;
    int SampleRate = 0;
    int SongBpm = 0;
    double SongPosBeats = 0;
};

static const GUID CLSID_VdjPlugin8 = {0xED8A8D87, 0xF4F9, 0x4DCD, {0xBD, 0x24, 0x29, 0x14, 0x12, 0xE9, 0x3B, 0x60}};
static const GUID IID_IVdjPluginBasic8 = {0xa1d90ea1, 0x4d0d, 0x42dd, {0xa4, 0xd0, 0xb8, 0xf3, 0x37, 0xb3, 0x21, 0xf1}};
static const GUID IID_IVdjPluginDsp8 = {0x7cfcf3f5, 0x6fb9, 0x434c, {0xb6, 0x03, 0xd7, 0x3a, 0x88, 0xf6, 0x72, 0x26}};

// ---------------------------------------------------------------- helpers
static const unsigned short kFirstPort = 47810;  // the first free port from here is used, and written down

static std::string UrlDecode(const std::string &s)
{
    std::string out;
    for (size_t i = 0; i < s.size(); ++i)
    {
        if (s[i] == '+') out += ' ';
        else if (s[i] == '%' && i + 2 < s.size() && isxdigit((unsigned char)s[i + 1]) && isxdigit((unsigned char)s[i + 2]))
        {
            out += (char)strtol(s.substr(i + 1, 2).c_str(), nullptr, 16);
            i += 2;
        }
        else out += s[i];
    }
    return out;
}

static std::string RandomToken()
{
    unsigned char bytes[24];
    if (BCryptGenRandom(nullptr, bytes, sizeof(bytes), BCRYPT_USE_SYSTEM_PREFERRED_RNG) != 0) return "";
    static const char *hex = "0123456789abcdef";
    std::string t;
    for (unsigned char b : bytes) { t += hex[b >> 4]; t += hex[b & 15]; }
    return t;
}

static std::wstring InfoFile()
{
    wchar_t *base = nullptr;
    std::wstring path;
    if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &base) == S_OK)
    {
        path = std::wstring(base) + L"\\KasaScreenReader";
        CreateDirectoryW(path.c_str(), nullptr);
        path += L"\\vdj-bridge.txt";
    }
    if (base) CoTaskMemFree(base);
    return path;
}

// A short record of what VirtualDJ did with the bridge, so Kasa can say why it cannot reach VirtualDJ
// (owner, 20 December 2026: installed and in the master effects, yet never reached). Kasa copies it to its log.
static void Log(const std::string &line)
{
    wchar_t *base = nullptr;
    std::wstring path;
    if (SHGetKnownFolderPath(FOLDERID_LocalAppData, 0, nullptr, &base) == S_OK)
    {
        path = std::wstring(base) + L"\\KasaScreenReader";
        CreateDirectoryW(path.c_str(), nullptr);
        path += L"\\vdj-bridge-log.txt";
    }
    if (base) CoTaskMemFree(base);
    if (path.empty()) return;
    WIN32_FILE_ATTRIBUTE_DATA info{};
    bool big = GetFileAttributesExW(path.c_str(), GetFileExInfoStandard, &info) && info.nFileSizeLow > 65536;
    HANDLE h = CreateFileW(path.c_str(), big ? GENERIC_WRITE : FILE_APPEND_DATA, FILE_SHARE_READ, nullptr,
                           big ? CREATE_ALWAYS : OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    SYSTEMTIME t;
    GetLocalTime(&t);
    char stamp[64];
    snprintf(stamp, sizeof(stamp), "%04d-%02d-%02d %02d:%02d:%02d pid %lu: ", t.wYear, t.wMonth, t.wDay, t.wHour,
             t.wMinute, t.wSecond, (unsigned long)GetCurrentProcessId());
    std::string text = std::string(stamp) + line + "\r\n";
    DWORD written = 0;
    WriteFile(h, text.data(), (DWORD)text.size(), &written, nullptr);
    CloseHandle(h);
}

static std::string GuidText(const GUID &g)
{
    char buf[64];
    snprintf(buf, sizeof(buf), "%08lx-%04x-%04x-%02x%02x", (unsigned long)g.Data1, g.Data2, g.Data3, g.Data4[0],
             g.Data4[1]);
    return buf;
}

static bool SendAll(SOCKET s, const std::string &data)
{
    size_t sent = 0;
    while (sent < data.size())
    {
        int n = send(s, data.data() + sent, (int)(data.size() - sent), 0);
        if (n <= 0) return false;
        sent += (size_t)n;
    }
    return true;
}

static void Reply(SOCKET s, int code, const std::string &body)
{
    const char *status = code == 200 ? "OK" : code == 401 ? "Unauthorized" : code == 404 ? "Not Found" : "Bad Request";
    std::string head = "HTTP/1.1 " + std::to_string(code) + " " + status +
                       "\r\nContent-Type: text/plain; charset=utf-8\r\nCache-Control: no-store\r\nConnection: close\r\n"
                       "Content-Length: " + std::to_string(body.size()) + "\r\n\r\n";
    SendAll(s, head + body);
}

// ---------------------------------------------------------------- one server for the whole program
// VirtualDJ can create the plugin more than once (an effect slot, a master slot, AutoStart in Pro). One server runs
// while any copy is loaded, and it asks VirtualDJ through the callbacks of a loaded copy.
class KasaBridge;
namespace server
{
    std::mutex lock;
    std::vector<KasaBridge *> loaded;
    SOCKET listener = INVALID_SOCKET;
    unsigned short port = 0;
    std::string token;
    std::atomic<bool> running{false};
    std::thread thread;
    VdjCallbacks8 *cb = nullptr;
}

static void WriteInfo()
{
    std::wstring file = InfoFile();
    if (file.empty()) return;
    std::string text = "port=" + std::to_string(server::port) + "\r\ntoken=" + server::token + "\r\n";
    HANDLE h = CreateFileW(file.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return;
    DWORD written = 0;
    WriteFile(h, text.data(), (DWORD)text.size(), &written, nullptr);
    CloseHandle(h);
}

// Some VirtualDJ providers expose a boolean only through GetInfo, not GetStringInfo.
// Limit the fallback to documented boolean queries so absent textual metadata never becomes a zero.
static bool BooleanQuery(const std::string &script)
{
    if (script == "browser_window 'songs'" || script == "browser_window 'folders'" || script == "record" ||
        script == "crossfader_disable" || script == "crossfader_hamster" || script == "fake_mixer")
        return true;
    if (script.size() < 8 || script.rfind("deck ", 0) != 0 || script[5] < '1' || script[5] > '4' || script[6] != ' ')
        return false;
    const std::string verb = script.substr(7);
    return verb == "loaded" || verb == "play" || verb == "is_audible" || verb == "loop" || verb == "pfl" ||
           verb == "pitch_lock" || verb == "auto_pitch_lock" || verb == "leftcross" || verb == "rightcross";
}

// A narrowly scoped numeric fallback for the added mixer checks. Never convert arbitrary text to zero.
static bool NumericQuery(const std::string &script)
{
    if (script == "crossfader" || script == "headphone_mix" || script == "get_crossfader_result \"full\"")
        return true;
    return script.size() >= 8 && script.rfind("deck ", 0) == 0 && script[5] >= '1' &&
           script[5] <= '4' && script[6] == ' ' && script.substr(7) == "get_bpm";
}

static bool BooleanText(const std::string &text)
{
    std::string lower = text;
    for (auto &c : lower) c = (char)tolower((unsigned char)c);
    return lower == "true" || lower == "false" || lower == "on" || lower == "off" ||
           lower == "yes" || lower == "no" || lower == "1" || lower == "0";
}

static void Handle(SOCKET client)
{
    std::string request;
    char buf[2048];
    while (request.find("\r\n\r\n") == std::string::npos && request.size() < 16384)
    {
        int n = recv(client, buf, sizeof(buf), 0);
        if (n <= 0) break;
        request.append(buf, n);
    }
    size_t lineEnd = request.find("\r\n");
    if (lineEnd == std::string::npos) return Reply(client, 400, "bad request");
    std::string line = request.substr(0, lineEnd);
    if (line.rfind("GET ", 0) != 0) return Reply(client, 400, "only GET");
    std::string target = line.substr(4, line.find(' ', 4) - 4);

    // The password, as Network Control takes it: "Authorization: Bearer <token>".
    std::string lower = request;
    for (auto &c : lower) c = (char)tolower((unsigned char)c);
    size_t auth = lower.find("\r\nauthorization: bearer ");
    std::string given = auth == std::string::npos ? "" :
        request.substr(auth + 24, request.find("\r\n", auth + 2) - (auth + 24));
    if (given != server::token) return Reply(client, 401, "password");

    size_t q = target.find('?');
    std::string path = target.substr(0, q);
    std::string script;
    if (q != std::string::npos)
    {
        std::string query = target.substr(q + 1);
        size_t at = query.find("script=");
        if (at != std::string::npos)
            script = UrlDecode(query.substr(at + 7, query.find('&', at) - (at + 7)));
    }
    std::lock_guard<std::mutex> guard(server::lock);  // a copy being unloaded waits for this answer
    if (script.empty() || !server::cb) return Reply(client, 400, "no script");
    if (path == "/query")
    {
        char result[4096] = {0};
        if (server::cb->GetStringInfo(script.c_str(), result, sizeof(result) - 1) != S_OK) result[0] = 0;
        result[sizeof(result) - 1] = 0;
        if (BooleanQuery(script) && !BooleanText(result))
        {
            double value = -1.0;  // absence must not look like false
            if (server::cb->GetInfo(script.c_str(), &value) == S_OK && (value == 0.0 || value == 1.0))
                return Reply(client, 200, value == 1.0 ? "true" : "false");
            return Reply(client, 200, "");
        }
        if (NumericQuery(script) && result[0] == 0)
        {
            double value = -1.0;
            if (server::cb->GetInfo(script.c_str(), &value) == S_OK && std::isfinite(value) && value >= 0.0)
            {
                snprintf(result, sizeof(result), "%.8g", value);
            }
        }
        return Reply(client, 200, result);
    }
    if (path == "/execute")
        return Reply(client, 200, server::cb->SendCommand(script.c_str()) == S_OK ? "true" : "false");
    Reply(client, 404, "unknown");
}

static void Serve()
{
    while (server::running)
    {
        SOCKET client = accept(server::listener, nullptr, nullptr);
        if (client == INVALID_SOCKET) { if (!server::running) break; Sleep(50); continue; }
        DWORD timeout = 2000;
        setsockopt(client, SOL_SOCKET, SO_RCVTIMEO, (const char *)&timeout, sizeof(timeout));
        Handle(client);
        closesocket(client);
    }
}

static void StartServer()  // called with server::lock held
{
    if (server::running) return;
    server::token = RandomToken();
    if (server::token.empty()) { Log("could not make a password"); return; }
    WSADATA wsa;
    if (WSAStartup(MAKEWORD(2, 2), &wsa) != 0) { Log("network start failed"); return; }
    server::listener = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (server::listener == INVALID_SOCKET)
    {
        Log("socket failed: " + std::to_string(WSAGetLastError()));
        WSACleanup();
        return;
    }
    sockaddr_in addr{};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);  // this computer only, never the network
    server::port = 0;
    for (unsigned short p = kFirstPort; p < kFirstPort + 20; ++p)
    {
        addr.sin_port = htons(p);
        if (bind(server::listener, (sockaddr *)&addr, sizeof(addr)) == 0) { server::port = p; break; }
    }
    if (!server::port || listen(server::listener, 8) != 0)
    {
        Log("no free port from 47810 (error " + std::to_string(WSAGetLastError()) + ")");
        closesocket(server::listener);
        server::listener = INVALID_SOCKET;
        WSACleanup();
        return;
    }
    WriteInfo();
    server::running = true;
    server::thread = std::thread(Serve);
    Log("answering Kasa on 127.0.0.1 port " + std::to_string(server::port));
}

static void StopServer()  // called without server::lock
{
    server::running = false;
    if (server::listener != INVALID_SOCKET) { closesocket(server::listener); server::listener = INVALID_SOCKET; }
    if (server::thread.joinable()) server::thread.join();
    std::wstring file = InfoFile();
    if (!file.empty()) DeleteFileW(file.c_str());
    WSACleanup();
}

// ---------------------------------------------------------------- the plugin
class KasaBridge : public VdjPluginDsp8
{
public:
    HRESULT __stdcall OnLoad() override
    {
        std::lock_guard<std::mutex> guard(server::lock);
        server::loaded.push_back(this);
        if (!server::cb) server::cb = cb;
        Log(std::string("loaded by VirtualDJ (copy ") + std::to_string(server::loaded.size()) + ")" +
            (cb ? "" : ", but VirtualDJ gave no way to ask it questions"));
        StartServer();
        return S_OK;
    }

    HRESULT __stdcall OnGetPluginInfo(VdjPluginInfo8 *info) override
    {
        info->PluginName = "Kasa Bridge";
        info->Author = "Tech Vision GH";
        info->Description = "Lets Kasa Screen Reader read VirtualDJ's decks and browser for blind DJs";
        info->Version = "1.4";
        info->Flags = 0;
        info->Bitmap = nullptr;
        return S_OK;
    }

    HRESULT __stdcall OnProcessSamples(float *, int) override { return S_OK; }  // the sound passes unchanged

    ULONG __stdcall Release() override
    {
        bool last = false;
        {
            std::lock_guard<std::mutex> guard(server::lock);
            auto it = std::find(server::loaded.begin(), server::loaded.end(), this);
            if (it != server::loaded.end()) server::loaded.erase(it);
            if (server::cb == cb) server::cb = server::loaded.empty() ? nullptr : server::loaded.front()->cb;
            last = server::loaded.empty() && server::running;
        }
        if (last) { Log("VirtualDJ unloaded the bridge"); StopServer(); }
        delete this;
        return S_OK;
    }
};

// Exported by name through KasaBridge.def (Windows already declares this function for COM).
extern "C" HRESULT __stdcall DllGetClassObject(const GUID &rclsid, const GUID &riid,
                                                                    void **ppObject)
{
    static std::atomic<bool> first{true};
    if (first.exchange(false))
    {
        char exe[MAX_PATH] = {0};
        GetModuleFileNameA(nullptr, exe, MAX_PATH);
        Log(std::string("bridge 1.4 opened by ") + exe);  // never in DllMain: that runs under the loader lock
    }
    if (memcmp(&rclsid, &CLSID_VdjPlugin8, sizeof(GUID)) != 0)
    {
        Log("VirtualDJ asked for an unknown plugin class " + GuidText(rclsid));
        return CLASS_E_CLASSNOTAVAILABLE;
    }
    if (memcmp(&riid, &IID_IVdjPluginBasic8, sizeof(GUID)) != 0 &&
        memcmp(&riid, &IID_IVdjPluginDsp8, sizeof(GUID)) != 0)
    {
        Log("VirtualDJ asked for a plugin kind the bridge is not: " + GuidText(riid));
        return CLASS_E_CLASSNOTAVAILABLE;
    }
    Log(std::string("VirtualDJ created the bridge as a ") +
        (memcmp(&riid, &IID_IVdjPluginDsp8, sizeof(GUID)) == 0 ? "sound effect" : "plugin"));
    *ppObject = new KasaBridge();
    return NO_ERROR;
}

