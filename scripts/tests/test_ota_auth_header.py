"""Verify Ota::SetupHttp reuses the OTA-issued token as a Bearer header."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def extract_function(source, marker):
    start = source.index(marker)
    depth = 0
    for index in range(source.index('{', start), len(source)):
        if source[index] == '{':
            depth += 1
        elif source[index] == '}':
            depth -= 1
            if depth == 0:
                return source[start:index + 1]
    raise ValueError(f'Unclosed function: {marker}')


@unittest.skipUnless(shutil.which('c++'), 'requires a host C++ compiler')
class OtaAuthHeaderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        build = Path(cls.tmp.name)
        source = (ROOT / 'main/ota.cc').read_text(encoding='utf8')
        setup = extract_function(source, 'std::unique_ptr<Http> Ota::SetupHttp()')
        driver = r'''
#include <cassert>
#include <iostream>
#include <map>
#include <memory>
#include <string>

#define ESP_LOGI(...) ((void)0)

static std::string g_token;
static std::map<std::string, std::string> g_headers;

struct Http {
    void SetHeader(const char* name, const char* value) {
        g_headers[name] = value;
    }
    void SetHeader(const char* name, const std::string& value) {
        g_headers[name] = value;
    }
};
struct Lang {
    static constexpr const char* CODE = "zh-CN";
};
struct Network {
    std::unique_ptr<Http> CreateHttp(int) { return std::make_unique<Http>(); }
};
struct Board {
    static Board& GetInstance() {
        static Board board;
        return board;
    }
    Network* GetNetwork() { return &network; }
    std::string GetUuid() { return "11111111-2222-4333-8444-555555555555"; }
    Network network;
};
struct SystemInfo {
    static std::string GetUserAgent() { return "example-board/2.5.4"; }
    static std::string GetMacAddress() { return "02:00:00:00:00:01"; }
};
struct Settings {
    Settings(const char*, bool) {}
    std::string GetString(const char* key) {
        return std::string(key) == "token" ? g_token : "";
    }
};
struct Ota {
    bool has_serial_number_ = false;
    std::string serial_number_;
    std::unique_ptr<Http> SetupHttp();
};
''' + setup + r'''
int main() {
    Ota ota;

    g_token.clear();
    g_headers.clear();
    ota.SetupHttp();
    assert(g_headers.find("Authorization") == g_headers.end());
    assert(g_headers["Device-Id"] == "02:00:00:00:00:01");
    assert(g_headers["Client-Id"] == "11111111-2222-4333-8444-555555555555");
    assert(g_headers["Activation-Version"] == "1");

    g_token = "ota-issued-token";
    g_headers.clear();
    ota.SetupHttp();
    assert(g_headers["Authorization"] == "Bearer ota-issued-token");

    g_token = "Bearer already-prefixed";
    g_headers.clear();
    ota.SetupHttp();
    assert(g_headers["Authorization"] == "Bearer already-prefixed");
    return 0;
}
'''
        (build / 'test_ota_auth.cc').write_text(driver, encoding='utf8')
        cls.binary = build / 'test_ota_auth'
        subprocess.run(['c++', '-std=c++17', '-Wall', '-Wextra', '-Werror',
                        str(build / 'test_ota_auth.cc'), '-o', str(cls.binary)], check=True)

    def test_setup_http_adds_optional_bearer_token(self):
        subprocess.run([str(self.binary)], check=True)


if __name__ == '__main__':
    unittest.main()
