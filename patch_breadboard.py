#!/usr/bin/env python3
"""把 kid941005/xiaozhi-nas-tf-music 的 NAS MP3 能力移植到面包板 bread-compact-wifi。

用法：python3 patch_breadboard.py <src_root>
每处改动都带严格断言，匹配失败立即报错，防止静默产生残缺固件。
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

MUSIC_TOOLS_CC = r'''#include "sdkconfig.h"
#ifdef CONFIG_WAVESHARE_NAS_TF_MUSIC

#include <expected>
#include <string>
#include <utility>
#include "application.h"
#include "mcp_server.h"

void InitializeAudioBoardMusicTools() {
    auto& mcp = McpServer::GetInstance();
    mcp.AddTool(
        "self.music.play_url",
        "Play an HTTP/HTTPS MP3 URL returned by the NAS music search tool. "
        "This queues playback and ends the current voice session; do not announce playback as "
        "completed.",
        PropertyList({Property("url", kPropertyTypeString).SetMaxLength(2048)}),
        [](const PropertyList& p) -> ToolResult {
            auto url = p["url"].value<std::string>();
            if ((!url.starts_with("http://") && !url.starts_with("https://")) ||
                url.find_first_of("\r\n\t ") != std::string::npos ||
                url.find('@') != std::string::npos)
                return std::unexpected("Expected HTTP/HTTPS MP3 URL without embedded credentials");
            Application::GetInstance().RequestMusic(std::move(url));
            return std::string("Playback requested; actual download/decoding may still fail.");
        });

    mcp.AddTool(
        "self.music.status",
        "Get actual music status: idle, queued, playing, completed, failed or stopped.",
        PropertyList(), [](const PropertyList&) -> ReturnValue {
            static const char* names[] = {"idle",      "queued", "playing",
                                          "completed", "failed", "stopped"};
            int status = Application::GetInstance().GetMusicStatus();
            return std::string(names[status >= 0 && status < 6 ? status : 0]);
        });

    mcp.AddTool("self.music.stop",
                "Stop NAS or TF music and cancel any queued music request.",
                PropertyList(), [](const PropertyList&) -> ReturnValue {
                    Application::GetInstance().RequestMusicStop();
                    return std::string("Stop requested.");
                });
}
#endif
'''


def replace_once(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    count = text.count(old)
    if count != 1:
        raise SystemExit(f"FAIL: {path} expected 1 occurrence of {old!r}, found {count}")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    print(f"OK: {path}")


def main() -> int:
    if len(sys.argv) != 2:
        raise SystemExit("usage: patch_breadboard.py <src_root>")
    root = Path(sys.argv[1]).resolve()

    # 1. Kconfig: 把音乐宏的依赖从微雪板改为面包板（保留宏名）
    replace_once(
        root / "main/Kconfig.projbuild",
        'config WAVESHARE_NAS_TF_MUSIC\n'
        '    bool "Enable NAS MP3 and TF music tools"\n'
        '    depends on BOARD_TYPE_WAVESHARE_ESP32_S3_AUDIO_BOARD\n',
        'config WAVESHARE_NAS_TF_MUSIC\n'
        '    bool "Enable NAS MP3 and TF music tools"\n'
        '    depends on BOARD_TYPE_BREAD_COMPACT_WIFI\n',
    )

    # 2. config.json: 追加 128x32 音乐构建变体
    cfg_path = root / "main/boards/bread-compact-wifi/config.json"
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg["builds"] = [b for b in cfg["builds"] if b.get("name") != "bread-compact-wifi-music"]
    cfg["builds"].append({
        "name": "bread-compact-wifi-music",
        "sdkconfig_append": [
            "CONFIG_OLED_SSD1306_128X32=y",
            "CONFIG_WAVESHARE_NAS_TF_MUSIC=y",
        ],
    })
    cfg_path.write_text(json.dumps(cfg, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OK: {cfg_path}")

    # 3. 新增面包板版 music_tools.cc（去掉 TF 卡相关代码）
    tools_path = root / "main/boards/bread-compact-wifi/music_tools.cc"
    tools_path.write_text(MUSIC_TOOLS_CC, encoding="utf-8")
    print(f"OK: {tools_path}")

    # 4. 板级初始化中调用工具注册
    board_path = root / "main/boards/bread-compact-wifi/compact_wifi_board.cc"
    replace_once(
        board_path,
        '#include "assets/lang_config.h"\n',
        '#include "assets/lang_config.h"\n\n'
        '#ifdef CONFIG_WAVESHARE_NAS_TF_MUSIC\n'
        'void InitializeAudioBoardMusicTools();\n'
        '#endif\n',
    )
    replace_once(
        board_path,
        '    void InitializeTools() {\n'
        '        static LampController lamp(LAMP_GPIO);\n'
        '    }\n',
        '    void InitializeTools() {\n'
        '        static LampController lamp(LAMP_GPIO);\n'
        '#ifdef CONFIG_WAVESHARE_NAS_TF_MUSIC\n'
        '        InitializeAudioBoardMusicTools();\n'
        '#endif\n'
        '    }\n',
    )
    print("ALL PATCHES APPLIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
