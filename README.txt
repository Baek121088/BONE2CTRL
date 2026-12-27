BONE2CTRL Release v0.0.4  |  Autodesk Maya 2022-2027  |  Windows / macOS / Linux
=============================================================================
MMD / VRM / UEModel 캐릭터 리깅 도구 (피커와 Apex Overlap 포함)
MMD / VRM / UEModel control rig toolbox with a built-in Animation Picker and Apex Overlap.


설치 (한국어)
-------------
1. zip을 풀고 Maya를 켭니다.
2. BONE2CTRL_Install.py 파일 하나를 Maya 뷰포트에 끌어다 놓습니다. 모든 Maya 버전에서 같은 파일을 씁니다.
3. 설치가 끝나면 창이 열리고, 지금 셸프에 BONE2CTRL 버튼이 생깁니다. 받은 파일은 지워도 됩니다.
관리자 권한, 추가 프로그램, 환경 변수가 필요 없습니다. Maya 버전이 여러 개면 버전마다 한 번씩 설치하세요.

업데이트: Maya를 껐다 켠 뒤 새 버전의 BONE2CTRL_Install.py를 똑같이 끌어다 놓습니다. 설정, 저장한 컨트롤러와 포즈는 그대로 남습니다.

설치가 안 될 때
- 끌어다 놓아도 반응이 없으면: Maya를 관리자 권한으로 실행하면 Windows가 끌어다 놓기를 막습니다. 보통 방법으로 켜거나,
  스크립트 에디터의 Python 탭에 아래 한 줄을 넣고 실행하세요(경로는 내 파일 위치로 바꾸세요).
      exec(open(r"C:\Downloads\BONE2CTRL_Install.py", encoding="utf-8").read())
- "파일을 쓰지 못했습니다"가 나오면: Windows 보안 > 랜섬웨어 방지 > 제어된 폴더 액세스나 백신이 Maya를 막고 있는지 확인하세요.
- "신뢰할 수 없는 플러그인" 창이 나오면: kallos_ui_undo.py와 kallos_overlap_solver.py는 BONE2CTRL의 파일입니다. 허용을 누르세요.
- Maya 2022는 기본 Python 3 모드로 켜세요(-pythonver 2 없이).

제거: 문서/maya/<버전>/scripts/BONE2CTRL 폴더와 셸프 버튼을 지웁니다.
C:/ProgramData/BONE2CTRL (또는 C:/Users/Public/BONE2CTRL)에도 파일이 있을 수 있습니다.
그 안의 plugins 폴더는 지워도 됩니다. textures 폴더에는 저장한 씬이 쓰는 텍스처가 있으니 남겨 두세요.


INSTALLATION
------------
1. Unzip the archive and start Maya.
2. Drag the single file  BONE2CTRL_Install.py  into the Maya viewport. The same file is for every Maya version.
3. BONE2CTRL opens and a BONE2CTRL button is added to the current shelf. You may delete the downloaded files.
No admin rights, pip packages (NumPy included) or environment variables are needed.
Several Maya versions on one computer: install once in each of them.
It is installed to  Documents/maya/<version>/scripts/BONE2CTRL.

Updating: restart Maya, then drag the BONE2CTRL_Install.py of the new version in the same way.
Settings, saved controls and poses are kept.

If it does not install
- Nothing happens when you drop the file: Windows blocks drag and drop into a Maya that runs as administrator. Start Maya
  the normal way, or run this line in the Python tab of the Script Editor (with the place of your file):
      exec(open(r"C:\Downloads\BONE2CTRL_Install.py", encoding="utf-8").read())
- "These files could not be written": check that Windows Security > Ransomware protection > Controlled folder access,
  or an antivirus program, does not block Maya.
- Maya asks about an untrusted plug-in: kallos_ui_undo.py and kallos_overlap_solver.py belong to BONE2CTRL. Press Allow.
- Maya 2022: use the default Python 3 mode (without -pythonver 2).

UNINSTALL
Delete  Documents/maya/<version>/scripts/BONE2CTRL  and remove the BONE2CTRL shelf button.
There may also be files in C:/ProgramData/BONE2CTRL (or C:/Users/Public/BONE2CTRL).
The plugins folder in it can be deleted. Keep the textures folder: your saved scenes use the pictures in it.


インストール (日本語)
---------------------
zip を展開し、BONE2CTRL_Install.py 1 ファイルを Maya のビューポートにドラッグ & ドロップします。どの Maya でも同じファイルです。
反応がないときは Maya を管理者権限なしで起動してください。更新するときは、Maya を再起動してから同じ手順で行います。

安装 (中文)
-----------
解压 zip，把 BONE2CTRL_Install.py 这一个文件拖放到 Maya 视口中。所有 Maya 版本都用同一个文件。
如果没有反应，请不要以管理员身份运行 Maya。更新时先重启 Maya，再用同样的方法安装。


지원 버전 / SUPPORTED VERSIONS
------------------------------
Maya 2022 (Python 3.7) · 2023 (3.9) · 2024 (3.10) with PySide2, Maya 2025 · 2026 · 2027 with PySide6
Windows Maya 2025에서 실행해 검증했습니다. 나머지 버전은 구성과 구문 검사만 했습니다.
Runtime tested on Windows Maya 2025 only. The other versions were checked for structure and syntax.
Language: English / 한국어 / 日本語 / 中文 (Settings button at the top right).

LAUNCH FROM THE SCRIPT EDITOR (Python)
    import BONE2CTRL
    BONE2CTRL.show()


모델 불러오기 전에 / BEFORE YOU IMPORT A MODEL
----------------------------------------------
먼저 장면을 저장하세요. UEModel 가져오기는 실행 취소할 수 없습니다.
모델 가져오기에서 같은 캐릭터의 .uemodel 파트를 함께 선택하세요. 기본 배율 1 = 1 cm.
Materials 및 Textures 폴더는 모델 옆에 유지하세요. 다른 캐릭터와 함께 쓰는 텍스처는 가까운 폴더에서 이름으로 찾습니다.
경로에 한글·일본어·중국어가 있는 텍스처는 영어 이름의 복사본을 C:/ProgramData/BONE2CTRL에 만들어 씁니다. 원본 파일은 그대로입니다.
Maya 씬에는 텍스처의 경로만 저장됩니다. 텍스처 폴더를 옮기거나 이름을 바꿔서 파일이 없으면 창 맨 위에 경고가 나옵니다.
'텍스처 복구'를 누르면 자동으로 찾아 연결합니다. 그래도 남으면 '폴더 선택…'으로 들어 있는 폴더를 알려 주세요.
모델이나 게임 리소스는 포함하지 않습니다.
이전 DynAO 연결은 BONE2CTRL을 열 때, 또는 연 상태에서 장면을 불러올 때 자동 복구됩니다. 변경을 유지하려면 장면을 저장하세요.
Windows x64에는 ZSTD가 들어 있습니다. 다른 OS에서 ZSTD 파일을 열려면 시스템 libzstd가 필요합니다.

Save first. UEModel import cannot be undone. Select the parts of one character together. Scale 1 = 1 cm.
Keep Materials and Textures beside the models. Textures shared with another character of the set are looked up by name in the
folders nearby. No models or game assets are included.
Textures with other than English letters in their path are used through copies with English names in C:/ProgramData/BONE2CTRL.
Your own files are not renamed. A Maya scene stores only the paths of its textures. When files are gone from their place, a
warning appears at the very top of the window: press Recover textures. For the ones that stay missing, use Choose folder…
Cloth with a lining on the same place becomes a mesh of its own (..._Lined) that is drawn from its front only.
Of two hairs made for with and without a hat only the fitting one is shown.
Opening BONE2CTRL or loading a scene while it is open automatically repairs old DynAO connections. Save the scene to keep changes.
Windows x64 bundles Zstandard. Other platforms need system libzstd for ZSTD files.

TOOLS & WORKFLOW
----------------
  AI         AI Assistance (Let an AI do everything)
  1 Prepare  Import Model (PMX / PMD / X / VRM 0.x & 1.0 / VRMA / glTF / UEModel / FBX /
             OBJ / USD / ABC / DAE / DXF / MA / MB), Bone Names
  2 Rig      Quick Menu (Auto Biped), FK Controls, Arms & Legs (IK/FK + Foot Roll + Finger
             Grip), Spine / Neck & Head, Mirror, Squash & Stretch, Face (Face Board + Morph Sliders),
             Control Library
  3 Finish   Control Style, Organize
  4 Animate  Picker (Animation Picker with built-in AI), Apex Overlap (Overlap,
             Spring/Verlet Physics, Colliders & Surface Jiggle), Motion Capture (RGBMoCap)
  Top bar    Character, Character light, Quick Start (step-by-step guide), Settings

UNDO / REDO
-----------
Ctrl+Z and Ctrl+Y (or Ctrl+Shift+Z) undo and redo both Maya scene edits and
BONE2CTRL slider/field values together. One slider drag records a single undo step.

피커 (4 애니메이트 > 피커)
1. '자동 지정'을 누릅니다. 내장 AI가 캐릭터를 찾아 몸, 손, 발 버튼을 만듭니다. 캐릭터가 여럿이면 원하는 캐릭터의 컨트롤러를 먼저 선택하세요.
2. 잘못된 버튼은 맞는 컨트롤러를 선택한 뒤 그 버튼을 오른쪽 클릭해 지정합니다. 다음부터 그 리그에서 기억합니다.
만든 피커는 씬마다 자동으로 보존됩니다. 창이나 Maya를 껐다가 다시 열어도, 씬을 저장하지 않았어도 그 씬의 피커가 그대로 나옵니다. 씬을 저장하면 씬 파일에도 들어가 다른 컴퓨터에서도 열립니다. 이름이 없는 새 씬은 씬을 저장해야 남습니다.
씬에 없는 컨트롤러의 버튼은 숨깁니다. Hip, 두 번째 목, 척추 개수, 발가락 버튼은 리그에 있을 때만 나옵니다. 맞는 자리가 없는 컨트롤러는 '추가' 탭에 모읍니다.
확신도와 근거, 옵션은 AI 메뉴 > 'AI 지정'에 있습니다. 챗봇, API, 로컬 에이전트도 AI 메뉴에 있으며 꼭 쓸 필요는 없습니다.
내장 AI는 이 컴퓨터에서만 실행되고 아무것도 보내지 않습니다. 직접 고친 내용은 사용자 폴더의 .arugs/learned_rigs.json에 저장하며, 'AI 지정' 창에서 지울 수 있습니다.
두 다리로 선 캐릭터용입니다. 네발 동물, 소품, 이름에 뜻이 없는 리그는 비는 버튼이 많습니다. 채운 뒤 한 번 확인하세요.
마우스를 뷰포트로 옮기면 Maya 창이 피커 앞으로 오고 단축키가 바로 먹습니다. 피커 창은 위치도 모습도 그대로입니다. 보이는 부분에 마우스를 올리면 다시 앞으로 옵니다. 완전히 가려졌을 때는 작은 '피커' 탭에 마우스를 올리세요. 피커 설정에서 끌 수 있습니다(Windows).
AI 어시스턴트에서 '피커도 함께 만들기'를 켜면 리그가 끝난 뒤 피커도 만듭니다. 저장하지 않은 다른 캐릭터의 피커가 열려 있으면 .arugs/backup에 보관합니다.

Picker (4 Animate > Picker)
1. Press Auto Assign. The built-in AI finds the character and makes the buttons for body, hands and feet. With several characters, select a controller of the one you want first.
2. For a wrong button, select the right controller, then right-click the button and assign it. This is remembered for that rig.
The picker you made is kept with each scene by itself. Close the window or Maya, even without saving the scene, and it is there again with that scene. When the scene is saved, the picker is in the scene file too and opens on another computer. A new scene without a name has to be saved first.
Buttons of controllers that are not in the scene are hidden. Hip, a second neck, the number of spine buttons and the toes appear only when the rig has them. Controllers without a fitting place go to the More tab.
How sure it is of each button, the reasons and the options are in AI menu > AI Assign. The chatbot, API and local agent ways are in the AI menu too; you do not need them.
The built-in AI runs only on this computer and sends nothing. Your corrections are kept in .arugs/learned_rigs.json in your user folder. The AI Assign window can clear them.
It is made for characters on two legs. Four-legged animals, props and rigs with meaningless names keep many empty places. Look over the result once.
Move the mouse onto the viewport: Maya's window comes in front of the picker and the hot keys work at once. The picker keeps its place and its look. Move the mouse to the part that still shows and it is in front again. When it is covered completely, use the small Picker tab. You can switch this off in the picker settings (Windows).
With Make the picker too in AI Assistance, the picker is made after the rig. An unsaved picker of another character is kept in .arugs/backup.

모션 캡처 (4 애니메이트 > 모션 캡처)
1. 'RGBMoCap용으로 내보내기'로 캐릭터를 FBX로 저장합니다. 씬의 본 이름, 리그, 포즈는 바뀌지 않습니다. 숨긴 메쉬는 넣지 않습니다.
2. RGBMoCap에서 그 FBX를 캐릭터로 불러와 동작을 입히고 Export Character (FBX)로 저장합니다.
3. 캐릭터에 퀵 리그가 있는 씬에서 그 FBX를 고르고 '동작을 컨트롤러로 옮기기'를 누릅니다.
FK와 IK에 모두 키가 들어가고, 프레임마다 키가 하나씩 생깁니다. 머리카락, 옷, 얼굴은 움직이지 않습니다.
바이너리 FBX만 읽습니다. 컨트롤러에 구속이나 애니메이션 레이어가 걸려 있으면 먼저 베이크하거나 지우세요.

Motion capture (4 Animate > Motion Capture)
1. Export for RGBMoCap writes the character as an FBX. Bone names, rig and pose in the scene do not change. Hidden meshes
   are left out.
2. In RGBMoCap, load that FBX as the character, apply the motion and save it with Export Character (FBX).
3. In a scene where the character has its rig from Quick Menu, choose that FBX and press Put the motion on the controls.
FK and IK both get keys, one on every frame. Hair, cloth and face do not move.
Only binary FBX files are read. Bake or remove constraints and animation layers on the controls first.

본 이름을 AI로 짓기 (1 준비 > 본 이름)
1. 'AI 프롬프트 복사'를 누르고 ChatGPT, Claude, Gemini 같은 AI 채팅에 붙여 넣습니다. 이름 규칙은 위에서 고릅니다.
2. 답변을 모두 복사하고 'AI 답변 붙여 넣기'를 누르면 표에 이름이 들어갑니다. 확인한 뒤 '새 이름 적용'을 누르세요.
답변이 중간에 잘리면 AI에게 이어서 써 달라고 한 뒤 그 부분도 똑같이 붙여 넣으세요. 앞의 이름은 남아 있습니다.
본 이름과 위치, 부모 본의 이름이 그 AI 채팅으로 전달됩니다. 모델 파일은 전달되지 않습니다.

Name the bones with an AI (1 Prepare > Bone Names)
1. Press Copy AI prompt and paste it into any AI chat such as ChatGPT, Claude or Gemini. The naming standard above is used.
2. Copy the whole answer and press Paste AI answer. The names go into the table. Check them, then press Apply new names.
When the answer was cut off, ask the AI to continue and paste that part in the same way. The names before it stay.
The chat receives the names, positions and parents of the bones, not the model file.

Quick Menu > 3. Skirt Follow (optional)
Choose Add / Select Skirt Follow to use the current pose or enable the checkbox before 1-Click Build.
The helper needs a skinned pelvis, paired thighs and knees, and separate skinned skirt chains.
It follows the thigh direction, not geometry collisions. Some poses need manual adjustment.
On SkirtFollow_ctrl, key Follow (0–1), Front / Back / Side, CrossFollow and individual Adjust channels.
Remove Skirt Follow removes the drivers and adjustment keys. Save your scene before rig changes.

퀵 메뉴 > 3. 치마 다리 따라가기
포즈를 잡은 상태에서도 추가 / 선택을 눌러 적용할 수 있습니다. 새 리그는 원클릭 빌드 포함 옵션을 켜세요.
스킨에 연결된 골반, 양쪽 허벅지와 무릎, 독립된 치마 본 체인이 필요합니다.
SkirtFollow_ctrl의 채널 박스에서 Follow(자동 강도), Front / Back / Side(방향별 강도),
CrossFollow(반대쪽 영향), Adjust(개별 보정각)를 키프레임으로 조절합니다.
자동 강도 0에서도 수동 보정은 유지됩니다. 깊은 굽힘이나 비틀림은 직접 보정하세요.
치마 따라가기 제거 시 전용 보정 키도 제거됩니다. 작업 전 장면을 저장하세요.

Quick Menu > Optional: foot guides
Skip it unless a foot rolls around the wrong spot. Show foot guides opens a view of both soles.
Drag only the coloured points that miss the shoe, copy one foot to the other if needed, then use 1-Click Build
(or Apply to the rig on a finished rig). Sole height is always measured from the mesh.

퀵 메뉴 > 선택: 발 가이드 조정
발이 엉뚱한 곳을 축으로 구를 때만 쓰세요. 발 가이드 보이기를 누르면 두 발바닥이 보입니다.
신발과 안 맞는 색깔 점만 끌어서 옮기고, 필요하면 반대쪽 발에 복사한 뒤 원클릭 빌드를 누르세요.
이미 만든 리그에서는 리그에 적용을 누릅니다. 발바닥 높이는 항상 메시에서 자동으로 잽니다.

Several characters / animated characters
Click the body or a bone of the character, then press 1-Click Build. The rig does not play keys that were on the bones.
They are kept, and come back with Remove Quick Rig.

Bones with unusual names
The names are read first, and the shape of the skeleton when they say nothing. Press Detect whole character on the Quick Menu page and check the list, then press 1-Click Build.
When a part is missing, name the bones first: 1 Prepare > Bone Names (also with a chatbot), or AI Assistance with an API key or a CLI.

여러 캐릭터 / 애니메이션이 있는 캐릭터
캐릭터의 몸이나 뼈를 클릭한 뒤 원클릭 빌드를 누르세요. 뼈에 있던 키는 리그에서 재생되지 않습니다.
키는 보관되며, 퀵 리그 제거를 누르면 돌아옵니다.

뼈 이름이 낯선 캐릭터
먼저 뼈 이름을 읽고, 이름으로 알 수 없으면 뼈대의 모양을 봅니다. 퀵 메뉴에서 '전체 캐릭터 자동 감지'를 눌러 목록을 확인한 뒤 원클릭 빌드를 누르세요.
빠진 부위가 있으면 이름을 먼저 지으세요. 1 준비 > 본 이름(챗봇도 가능), 또는 API 키나 CLI를 쓰는 AI 어시스턴트가 있습니다.

Squash & Stretch (page 2 Rig > Squash & Stretch) - the whole body, in the style of Rigify
1. Build the rig, tick the parts (or select a control, a bone, a tail or a hair chain) and press Add.
2. Move the coloured balls, or pull the chest, head, hand, foot or finger controls away from the body.
   Every part gets longer and thinner, or shorter and thicker. Turn a ball (Y) to twist, scale it (X / Z) to thicken.
3. Remove puts the rig, its keys and the skin back to how they were.
Skirts, capes and bags that hang from the body keep their own size and move along. Hair, eyes and short
clothes on an arm or leg stretch together with that part.
Export stretched animation as Alembic: it comes out exactly the same. FBX cannot store this kind of stretch,
so strongly pulled poses look different in the game engine. Poses without a pull are exact in FBX as well.
A rig that was imported or referenced from another file: add or remove parts in the rig file itself.
Pulling the balls works everywhere.
One exception: extra FK controls on PMX twist bones. A pose that turns them changes on that arm, so reset them before you press Add.

스쿼시 & 스트레치 (2 리그 > 스쿼시 & 스트레치) - Rigify처럼 온몸이 늘어나고 눌립니다
1. 리그를 만든 뒤 부위를 체크하고(또는 컨트롤러 · 뼈 · 꼬리 · 머리카락을 선택하고) 적용을 누르세요.
2. 색깔 공을 움직이거나 가슴 · 머리 · 손 · 발 · 손가락 컨트롤러를 몸에서 멀리 당기세요.
   길어지면 가늘어지고 눌리면 통통해집니다. 공을 돌리면(Y) 비틀리고, 크기(X / Z)를 바꾸면 굵어집니다.
3. 제거를 누르면 리그와 키, 스킨이 적용 전으로 돌아갑니다.
몸통에 달린 치마 · 망토 · 가방은 제 크기를 지키며 따라 움직입니다.
머리카락과 눈, 팔이나 다리에 달린 짧은 옷은 그 부위와 함께 늘어납니다.
늘어난 애니메이션은 Alembic으로 내보내면 똑같이 나옵니다. FBX는 이런 늘어남을 저장할 수 없어서
세게 당긴 포즈는 게임 엔진에서 다르게 보입니다. 당기지 않은 포즈는 FBX에서도 같습니다.
다른 파일에서 가져오거나 레퍼런스한 리그는 원본 리그 파일을 열어 거기서 적용하거나 제거하세요.
공을 당기는 것은 어디서나 됩니다.
PMX의 비틀림 뼈에 따로 단 FK 컨트롤러를 돌려 둔 포즈는 예외입니다. 적용하면 그 팔의 모양이 달라지니 되돌린 뒤 적용하세요.

Face board (page 2 Rig > Face)
Every morph is measured on the character and gets its control beside the part it moves, whatever the morph is called.
1. Press 'Build / rebuild face board'. Keys and the current expression are kept when a board is built again.
2. Something at the wrong place or with an unclear name: open 'Mapping, poses & gaze', choose another role in the table and press
   'Save mapping + build'. Export saves the table for other characters with the same morph names.
3. Morphs without a control are counted after the build. The table shows why: a copy of another morph, moves the body, moves nothing.
A square pad plays one morph in each direction. Two morphs at opposite ends of a slider cannot be on at the same time.
After sculpting a morph, build the board again or press Refresh.
MMD expressions made of bone movement only are not morphs in Maya and get no control.

페이스 보드 (2 리그 > 얼굴)
모프마다 캐릭터에서 실제로 움직이는 부위를 재서 그 옆에 컨트롤을 놓습니다. 모프 이름은 무엇이어도 됩니다.
1. '페이스 보드 만들기 / 다시 만들기'를 누르세요. 다시 만들어도 키와 현재 표정은 유지됩니다.
2. 자리가 틀렸거나 이름이 애매하면 '매핑 · 표정 · 시선'을 열고 표에서 다른 배치를 고른 뒤 '매핑 저장 및 보드 생성'을 누르세요.
   Export로 저장하면 모프 이름이 같은 다른 캐릭터에도 쓸 수 있습니다.
3. 컨트롤이 없는 모프는 만든 뒤에 개수로 알려 줍니다. 표에서 이유(같은 모양, 몸을 움직임, 움직임 없음)를 볼 수 있습니다.
네모 패드는 방향마다 모프 하나를 움직입니다. 막대의 양쪽 끝에 있는 두 모프는 동시에 켤 수 없습니다.
모프를 다시 조각했다면 보드를 다시 만들거나 새로고침을 누르세요.
뼈 움직임으로만 된 MMD 표정은 Maya에서 모프가 아니어서 컨트롤이 생기지 않습니다.

Character light (button at the top, on by default)
The face and the side in shadow no longer turn black. As in MMD, every material keeps an even brightness and only a part of the
picture depends on the light. It works inside the materials, so no light is added to the scene and Maya's default lighting is enough.
The button switches it on or off for the scene and for the next imports. Off gives the old materials back.
It is also applied to characters made with BONE2CTRL before, when their scene is opened, unless the scene has lights of its own.
Lights you add yourself change the picture less while it is on. Switch it off for final renders with your own lights.
After you connect another texture to a material by hand, switch it off and on once.
Settings > General: brightness of the side in shadow and of the side in light.
VRM toon materials already have their own shade color and stay as they are.
File > Export (FBX, OBJ ...) writes the materials without the light once BONE2CTRL was opened in this Maya session.
Switch the light off yourself before you export without BONE2CTRL, with the Game Exporter, with scripts that use FBXExport, and in the
rig file itself when the character is referenced. Otherwise materials can come out black in the other program.

Let an AI do everything (menu AI > AI Assistance)
1. Choose the AI, the model and the reasoning effort.
   Claude Code, Codex, Antigravity, OpenCode: install the program and sign in there once. No key is needed here.
   API (OpenRouter, Anthropic, any OpenAI-style address such as Ollama or LM Studio): paste your key and press Save key.
   On Windows the key is stored encrypted for your account. On other systems it is kept until Maya closes.
2. Choose the character file (.pmx, .vrm, .uemodel ...). Leave it empty to use the character in the scene.
3. Press Start. The plan and every step appear below. Stop ends the run after the step Maya is working on (a big import can
   take half a minute). What was done stays, and Ctrl+Z takes it back step by step, except the import of a .uemodel.
The rig uses the options of the Quick Menu page. The AI may only use BONE2CTRL functions in Maya, never its own scripts.
Names of bones, morphs, textures and files, and the part of the face each morph moves, are sent to the service you choose. The model file is not.
Use of the AI counts against your own plan or API credit. Small models such as Claude Haiku or
Gemini Flash-Lite are enough for most characters. Very small open models (gpt-oss-20b) often stop before the job is done.
The final check tests the rig itself. Look at a few poses yourself before you animate.

캐릭터 조명 (위쪽 버튼, 기본 켜짐)
얼굴과 그늘진 쪽이 더 이상 검게 되지 않습니다. MMD처럼 모든 재질에 고른 밝기를 주고, 일부만 빛의 방향에 따라 달라집니다.
재질 안에서 동작하므로 씬에 라이트가 추가되지 않고, Maya의 기본 조명만으로 보입니다.
버튼을 누르면 지금 씬과 다음에 불러올 캐릭터에 켜지거나 꺼집니다. 끄면 원래 재질로 돌아갑니다.
전에 BONE2CTRL로 만든 캐릭터도 씬을 열 때 적용됩니다. 직접 놓은 라이트가 있는 씬이면 자동으로 켜지 않습니다.
켜져 있으면 직접 놓은 라이트의 효과가 약해집니다. 내 라이트로 최종 렌더를 할 때는 끄세요.
재질에 다른 텍스처를 직접 연결했다면 조명을 한 번 껐다 켜세요.
설정 > 일반에서 그늘진 쪽과 빛 받는 쪽의 밝기를 바꿀 수 있습니다.
VRM 툰 재질은 이미 자기 그늘 색이 있어서 그대로 둡니다.
Maya를 켠 뒤 BONE2CTRL을 한 번 열었다면, 파일 > 내보내기(FBX, OBJ 등)는 조명이 없는 원래 재질로 저장합니다.
BONE2CTRL을 열지 않고 내보낼 때, Game Exporter나 FBXExport 스크립트를 쓸 때는 먼저 조명을 끄세요. 레퍼런스한 캐릭터는 원본 리그 파일에서 끄세요.
끄지 않으면 다른 프로그램에서 재질이 검게 나올 수 있습니다.

AI에게 전부 맡기기 (AI > AI 어시스턴트)
1. AI와 모델, 추론 강도를 고릅니다.
   Claude Code, Codex, Antigravity, OpenCode: 그 프로그램을 설치하고 한 번 로그인해 두면 됩니다. 여기에 키를 넣을 필요가 없습니다.
   API(OpenRouter, Anthropic, Ollama · LM Studio 같은 OpenAI 방식의 주소): 키를 붙여 넣고 키 저장을 누르세요.
   Windows에서는 내 계정에서만 풀리도록 암호화해 저장합니다. 다른 OS에서는 Maya를 닫을 때까지만 기억합니다.
2. 캐릭터 파일(.pmx, .vrm, .uemodel 등)을 고릅니다. 비워 두면 씬에 있는 캐릭터로 작업합니다.
3. 시작을 누릅니다. 아래에 계획표와 지금 하는 일이 나옵니다. 중지하면 Maya가 하고 있던 단계까지만 끝내고 멈춥니다(큰 모델 불러오기는 30초쯤 걸립니다).
   한 작업은 남으며 Ctrl+Z로 한 단계씩 되돌릴 수 있습니다. .uemodel 불러오기는 되돌릴 수 없습니다.
리그는 퀵 메뉴 페이지에서 정한 옵션으로 만듭니다. AI는 Maya에서 BONE2CTRL 기능만 쓰고 직접 만든 스크립트는 실행하지 않습니다.
뼈, 모프, 텍스처, 파일의 이름과 모프가 움직이는 얼굴 부위는 고른 서비스로 전송됩니다. 모델 파일은 보내지 않습니다.
AI 사용량은 본인의 요금제나 API 잔액에서 나갑니다. Claude Haiku나 Gemini Flash-Lite 정도의 작은 모델이면 대부분 충분합니다.
gpt-oss-20b처럼 아주 작은 공개 모델은 끝까지 못 가는 일이 많습니다.
최종 검사는 리그의 동작을 검사합니다. 애니메이션을 시작하기 전에 몇 가지 포즈를 직접 확인하세요.
