# BONE2CTRL

MMD / VRM / UEModel 캐릭터를 위한 Autodesk Maya 컨트롤 리그 도구입니다. 애니메이션 피커와 오버랩이 들어 있습니다.
A control rig toolbox for MMD / VRM / UEModel characters in Autodesk Maya, with a built-in animation picker and overlap.

애니메이션을 만든 캐릭터는 렌더링용으로 Blender와 Unreal Engine 5에 보낼 수 있습니다.
The animated character can be sent to Blender and Unreal Engine 5 for rendering.

**v0.0.7** · Maya 2022–2027 · Windows / macOS / Linux

## 설치

1. [Releases](../../releases/latest)에서 `BONE2CTRL_v0.0.7.zip`을 받아 압축을 풉니다.
2. `BONE2CTRL_Install.py`를 Maya 뷰포트에 끌어다 놓습니다.
3. 셸프에 생긴 BONE2CTRL 버튼으로 엽니다.

소스에서 바로 설치하려면 이 저장소를 받은 뒤 `install_drag_and_drop.py`를 뷰포트에 끌어다 놓으세요.
사용법과 문제 해결은 [README.txt](README.txt), 바뀐 점은 [CHANGELOG_v0.0.7.txt](CHANGELOG_v0.0.7.txt)에 있습니다.

## Install

1. Download `BONE2CTRL_v0.0.7.zip` from [Releases](../../releases/latest) and unzip it.
2. Drag `BONE2CTRL_Install.py` into the Maya viewport.
3. Open it with the BONE2CTRL button on the shelf.

To install from source, get this repository and drag `install_drag_and_drop.py` into the viewport instead.
See [README.txt](README.txt) for usage and troubleshooting and [CHANGELOG_v0.0.7.txt](CHANGELOG_v0.0.7.txt) for changes.

## AI

피커 자동 지정과 뼈 자동 인식의 내장 AI는 내 컴퓨터에서만 실행되며 아무것도 보내지 않습니다.
챗봇, API, CLI를 쓰는 AI 기능은 선택입니다. 쓰면 뼈, 모프, 텍스처, 파일의 이름과 모프가 움직이는 얼굴 부위가 고른 AI 서비스로 전송됩니다. 모델 파일 자체는 보내지 않습니다.
The built-in AI of the picker and of the bone detection runs on your computer only and sends nothing.
The AI features that use a chatbot, an API or a CLI are optional. When used, the names of bones, morphs, textures and files, and which part of the face each morph moves, are sent to the AI service you choose. Model files are not sent.
BONE2CTRL Local AI는 인터넷 없이 이 컴퓨터에서 실행됩니다. Qwen3 4B 모델 파일은 선택이며 따로 받습니다. [LOCAL_AI.txt](LOCAL_AI.txt)
BONE2CTRL Local AI runs on this computer without internet. The Qwen3 4B model file is optional and downloaded separately.

창을 열 때 GitHub 릴리즈에서 새 버전을 확인합니다. 설정에서 끌 수 있으며, 누르기 전에는 아무것도 내려받지 않습니다.
The window looks for a new version in the GitHub releases when it opens. It can be switched off in the settings, and nothing is downloaded before you click.

## 시험한 환경 / Tested on

실제로 실행해 시험한 것은 Windows의 Maya 2025입니다. 다른 버전은 문법과 Autodesk 문서로만 확인했습니다. 결과를 [Issues](../../issues)에 알려 주시면 도움이 됩니다.
Only Maya 2025 on Windows was actually run. The other versions were checked for syntax and against Autodesk's documentation. Reports in [Issues](../../issues) are welcome.
내보내기는 Blender 5.3과 Unreal Engine 5.9에서 시험했습니다.
The export was tested with Blender 5.3 and Unreal Engine 5.9.

## License

**상업적 이용은 자유, 재배포는 허락이 필요합니다.** 개인과 회사 모두 무료로 쓸 수 있고, 만든 리그와 애니메이션은 자유롭게 팔거나 납품할 수 있습니다.
BONE2CTRL 자체를 다시 올리거나, 나누거나, 팔거나, 다른 도구에 넣어 배포하려면(고친 것 포함) 먼저 [Issues](../../issues)에서 허락을 받아 주세요.

**Free for commercial use; redistribution needs permission.** Individuals and companies may use it at no cost, and what you make with it is yours to sell and deliver.
Ask in [Issues](../../issues) before you re-upload, share, sell or bundle BONE2CTRL itself, changed or not.

[PolyForm Internal Use License 1.0.0 with additional permissions](LICENSE). It covers every version offered from 2026-12-29 on. Copies obtained earlier under the MIT License keep those terms.

### Third-party parts

`kallos/render_export/blender_build.py`, the script that runs inside Blender, is by BAEK and under the MIT License written in the file.

The parts below keep their own licenses. `kallos/mmd_studio/libzstd.dll` is Zstandard 1.5.7 by Meta Platforms, Inc., under the [BSD license](kallos/mmd_studio/ZSTD_LICENSE.txt).
`kallos/han_table.py` is generated from Unicode CLDR data, under the [Unicode License v3](kallos/UNICODE_LICENSE.txt).
Format reference for `.uemodel`: [UEFormat](https://github.com/h4lfheart/UEFormat).
The CPU runtime in `kallos/local_cpu` is llama.cpp (MIT) with LLVM OpenMP. See [NOTICE.txt](kallos/local_cpu/NOTICE.txt).

Characters you import belong to their creators. Follow the terms of each model.
