"""Picker UI translations (English source text -> Korean / Japanese / Chinese).

The language follows the BONE2CTRL setting (kallos.i18n.language). Strings with
{placeholders} are format templates: call t("...{name}...", name=value).
"""

from __future__ import annotations

_IDX = {"ko": 0, "ja": 1, "zh": 2}


def _lang() -> str:
    try:
        from kallos.i18n import language

        return language()
    except Exception:
        return "en"


def t(text: str, **kwargs) -> str:
    lang = _lang()
    out = text
    if lang in _IDX:
        row = TR.get(text)
        if row and row[_IDX[lang]]:
            out = row[_IDX[lang]]
    if kwargs:
        try:
            return out.format(**kwargs)
        except (KeyError, ValueError, IndexError):
            return text.format(**kwargs)
    return out


TR = {
    # ---- Menus ----
    "&File": ("파일(&F)", "ファイル(&F)", "文件(&F)"),
    "New Picker": ("새 피커", "新規ピッカー", "新建拾取器"),
    "Open .argus...": (".argus 열기...", ".argus を開く...", "打开 .argus..."),
    "Open Recent": ("최근 파일", "最近使ったファイル", "最近打开"),
    "Save": ("저장", "保存", "保存"),
    "Save As...": ("다른 이름으로 저장...", "名前を付けて保存...", "另存为..."),
    "Exit": ("닫기", "閉じる", "关闭"),
    "&Edit": ("편집(&E)", "編集(&E)", "编辑(&E)"),
    "Local CLI Agent (Codex / Claude / Antigravity)...": ("로컬 CLI 에이전트 (Codex / Claude / Antigravity)...", "ローカル CLI エージェント (Codex / Claude / Antigravity)...", "本地 CLI 代理 (Codex / Claude / Antigravity)..."),
    "Chatbot Mode (Extract Prompt -> Paste Code)...": ("챗봇 모드 (프롬프트 추출 → 코드 붙여넣기)...", "チャットボットモード (プロンプト抽出 → コード貼り付け)...", "聊天机器人模式 (提取提示词 → 粘贴代码)..."),
    "Add Custom Button (Ctrl+Alt+Click)": ("사용자 버튼 추가 (Ctrl+Alt+클릭)", "カスタムボタンを追加 (Ctrl+Alt+クリック)", "添加自定义按钮 (Ctrl+Alt+单击)"),
    "Edit Selected Button...": ("선택한 버튼 편집...", "選択したボタンを編集...", "编辑所选按钮..."),
    "Assign Maya Selection to Selected Button": ("Maya 선택을 선택한 버튼에 지정", "Maya の選択を選択ボタンに割り当て", "将 Maya 选择分配给所选按钮"),
    "Delete Selected Button(s)": ("선택한 버튼 삭제", "選択したボタンを削除", "删除所选按钮"),
    "Clear Current Preset Buttons": ("현재 프리셋 버튼 모두 지우기", "現在のプリセットのボタンをすべて消去", "清除当前预设的所有按钮"),
    "Frame Selected (Zoom)": ("선택 항목 맞추기 (줌)", "選択項目をフレーム (ズーム)", "框显所选 (缩放)"),
    "Reset Zoom / Frame All": ("줌 초기화 / 전체 보기", "ズームをリセット / 全体表示", "重置缩放 / 全部框显"),
    "Show Unassigned Preset Guides": ("지정되지 않은 프리셋 가이드 표시", "未割り当てのプリセットガイドを表示", "显示未分配的预设参考"),
    "Settings...": ("설정...", "設定...", "设置..."),
    "&Preset": ("프리셋(&P)", "プリセット(&P)", "预设(&P)"),
    "&About": ("정보(&A)", "情報(&A)", "关于(&A)"),
    "About Picker": ("피커 정보", "ピッカーについて", "关于拾取器"),
    "Keyboard & Mouse Shortcuts": ("키보드 · 마우스 단축키", "キーボード・マウスのショートカット", "键盘与鼠标快捷键"),
    "Save Current Layout as Preset...": ("현재 배치를 프리셋으로 저장...", "現在のレイアウトをプリセットとして保存...", "将当前布局保存为预设..."),
    "Reload Presets": ("프리셋 다시 불러오기", "プリセットを再読み込み", "重新加载预设"),
    "Open Presets Folder": ("프리셋 폴더 열기", "プリセットフォルダーを開く", "打开预设文件夹"),
    "(No recent .argus files)": ("(최근 .argus 파일 없음)", "(最近の .argus ファイルはありません)", "(没有最近的 .argus 文件)"),
    # ---- Top bar ----
    "Preset:": ("프리셋:", "プリセット:", "预设:"),
    "NS:": ("NS:", "NS:", "NS:"),
    "Sync": ("갱신", "更新", "刷新"),
    "Refresh Maya namespaces": ("Maya 네임스페이스 새로 고침", "Maya のネームスペースを更新", "刷新 Maya 命名空间"),
    "Opacity:": ("불투명도:", "不透明度:", "不透明度:"),
    "Adjust controller button opacity (15% - 100%)": ("컨트롤러 버튼 불투명도 조절 (15% - 100%)", "コントローラーボタンの不透明度を調整 (15% - 100%)", "调整控制器按钮不透明度 (15% - 100%)"),
    "Zoom Out (-)": ("축소 (-)", "ズームアウト (-)", "缩小 (-)"),
    "Zoom In (+)": ("확대 (+)", "ズームイン (+)", "放大 (+)"),
    "Reset Zoom / Frame All (A) — Select controller & press F to frame": ("줌 초기화 / 전체 보기 (A) — 컨트롤러를 선택하고 F로 맞추기", "ズームをリセット / 全体表示 (A) — コントローラーを選んで F でフレーム", "重置缩放 / 全部框显 (A) — 选择控制器后按 F 框显"),
    "Extract visible curves as a prompt for ChatGPT / Gemini / Claude": ("보이는 커브를 ChatGPT / Gemini / Claude용 프롬프트로 추출", "表示中のカーブを ChatGPT / Gemini / Claude 用プロンプトとして抽出", "将可见曲线提取为 ChatGPT / Gemini / Claude 的提示词"),
    "Toggle {label} display between IK and FK (independent per limb)": ("{label} 표시를 IK / FK로 전환 (팔다리마다 따로)", "{label} の表示を IK / FK で切り替え (手足ごとに独立)", "在 IK / FK 之间切换 {label} 的显示 (每个肢体独立)"),
    "R Arm": ("오른팔", "右腕", "右臂"),
    "L Arm": ("왼팔", "左腕", "左臂"),
    "R Leg": ("오른다리", "右脚", "右腿"),
    "L Leg": ("왼다리", "左脚", "左腿"),
    "Body": ("몸", "ボディ", "身体"),
    "Hands": ("손", "手", "手部"),
    "IK Biped": ("IK 이족", "IK 二足", "IK 双足"),
    "FK Biped": ("FK 이족", "FK 二足", "FK 双足"),
    "Manual / Custom": ("수동 / 사용자", "手動 / カスタム", "手动 / 自定义"),
    # ---- Status bar ----
    "F: Frame Selected  |  Wheel/Alt+RMB: Zoom  |  MMB: Pan  |  Ctrl+Alt+Click: Create  |  Ctrl+Drag: Move": (
        "F: 선택 맞추기  |  휠/Alt+우클릭: 줌  |  가운데 버튼: 이동  |  Ctrl+Alt+클릭: 만들기  |  Ctrl+드래그: 옮기기",
        "F: 選択をフレーム  |  ホイール/Alt+右ドラッグ: ズーム  |  中ボタン: パン  |  Ctrl+Alt+クリック: 作成  |  Ctrl+ドラッグ: 移動",
        "F: 框显所选  |  滚轮/Alt+右键: 缩放  |  中键: 平移  |  Ctrl+Alt+单击: 创建  |  Ctrl+拖动: 移动",
    ),
    "Standalone Mock": ("단독 실행 (모의)", "スタンドアロン (モック)", "独立运行 (模拟)"),
    "Switched section to {name}.": ("{name} 탭으로 바꿨습니다.", "{name} タブに切り替えました。", "已切换到 {name} 选项卡。"),
    "{label} switched to {mode} display.": ("{label}: {mode} 표시로 바꿨습니다.", "{label}: {mode} 表示に切り替えました。", "{label}: 已切换为 {mode} 显示。"),
    "Auto-restored last session picker: {name}": ("지난 세션 피커를 자동으로 불러왔습니다: {name}", "前回のピッカーを自動で復元しました: {name}", "已自动恢复上次的拾取器: {name}"),
    "Could not restore {name}: {error}": ("{name}을(를) 불러오지 못했습니다: {error}", "{name} を復元できませんでした: {error}", "无法恢复 {name}: {error}"),
    "Created new picker.": ("새 피커를 만들었습니다.", "新しいピッカーを作成しました。", "已新建拾取器。"),
    "Open Picker File": ("피커 파일 열기", "ピッカーファイルを開く", "打开拾取器文件"),
    "Picker Files (*.argus);;All Files (*)": ("피커 파일 (*.argus);;모든 파일 (*)", "ピッカーファイル (*.argus);;すべてのファイル (*)", "拾取器文件 (*.argus);;所有文件 (*)"),
    "Picker Files (*.argus)": ("피커 파일 (*.argus)", "ピッカーファイル (*.argus)", "拾取器文件 (*.argus)"),
    "Failed to open .argus file:\n{error}": (".argus 파일을 열지 못했습니다:\n{error}", ".argus ファイルを開けませんでした:\n{error}", "无法打开 .argus 文件:\n{error}"),
    "Loaded picker: {name}": ("피커를 불러왔습니다: {name}", "ピッカーを読み込みました: {name}", "已加载拾取器: {name}"),
    "Save Picker File": ("피커 파일 저장", "ピッカーファイルを保存", "保存拾取器文件"),
    "Failed to save .argus file:\n{error}": (".argus 파일을 저장하지 못했습니다:\n{error}", ".argus ファイルを保存できませんでした:\n{error}", "无法保存 .argus 文件:\n{error}"),
    "Saved picker: {path}": ("피커를 저장했습니다: {path}", "ピッカーを保存しました: {path}", "已保存拾取器: {path}"),
    "Switched preset to {name}.": ("프리셋을 {name}(으)로 바꿨습니다.", "プリセットを {name} に切り替えました。", "已切换预设为 {name}。"),
    "Add at least one button before saving a reusable preset.": ("프리셋으로 저장하려면 버튼을 하나 이상 추가하세요.", "プリセットとして保存する前に、ボタンを 1 つ以上追加してください。", "保存为预设前请至少添加一个按钮。"),
    "Saved reusable preset '{name}' to Preset menu.": ("프리셋 '{name}'을(를) 프리셋 메뉴에 저장했습니다.", "プリセット '{name}' をプリセットメニューに保存しました。", "已将预设 '{name}' 保存到预设菜单。"),
    "Reloaded presets.": ("프리셋을 다시 불러왔습니다.", "プリセットを再読み込みしました。", "已重新加载预设。"),
    "Presets folder:\n{path}": ("프리셋 폴더:\n{path}", "プリセットフォルダー:\n{path}", "预设文件夹:\n{path}"),
    "Selected: {names}": ("선택: {names}", "選択: {names}", "已选择: {names}"),
    "Not found in Maya scene: {names}": ("Maya 씬에 없습니다: {names}", "Maya シーンに見つかりません: {names}", "Maya 场景中未找到: {names}"),
    "Created custom button '{label}' assigned to {names}.": ("사용자 버튼 '{label}'을(를) 만들고 {names}에 지정했습니다.", "カスタムボタン '{label}' を作成し {names} に割り当てました。", "已创建自定义按钮 '{label}' 并分配给 {names}。"),
    "Created custom button '{label}' (double-click to assign controls).": ("사용자 버튼 '{label}'을(를) 만들었습니다 (더블클릭해 컨트롤 지정).", "カスタムボタン '{label}' を作成しました (ダブルクリックでコントロールを割り当て)。", "已创建自定义按钮 '{label}' (双击以分配控制器)。"),
    "Select a picker button first to edit it.": ("편집할 피커 버튼을 먼저 선택하세요.", "編集するピッカーボタンを先に選択してください。", "请先选择要编辑的拾取器按钮。"),
    "Updated button '{label}'.": ("버튼 '{label}'을(를) 수정했습니다.", "ボタン '{label}' を更新しました。", "已更新按钮 '{label}'。"),
    "Select a picker button first.": ("피커 버튼을 먼저 선택하세요.", "ピッカーボタンを先に選択してください。", "请先选择一个拾取器按钮。"),
    "Select one or more controls in Maya first.": ("Maya에서 컨트롤을 먼저 선택하세요.", "Maya でコントロールを先に選択してください。", "请先在 Maya 中选择一个或多个控制器。"),
    "Assigned {names} to '{label}'.": ("{names}을(를) '{label}'에 지정했습니다.", "{names} を '{label}' に割り当てました。", "已将 {names} 分配给 '{label}'。"),
    "Select a controller in Maya first, then right-click the slot.": ("Maya에서 컨트롤러를 먼저 선택한 다음 슬롯을 우클릭하세요.", "Maya でコントローラーを選択してから、スロットを右クリックしてください。", "请先在 Maya 中选择控制器，然后右键单击该槽位。"),
    "Assigned {names} to slot '{label}'.": ("{names}을(를) 슬롯 '{label}'에 지정했습니다.", "{names} をスロット '{label}' に割り当てました。", "已将 {names} 分配给槽位 '{label}'。"),
    "Deleted {count} button(s).": ("버튼 {count}개를 삭제했습니다.", "ボタンを {count} 個削除しました。", "已删除 {count} 个按钮。"),
    "Clear all {count} buttons on '{name}'?": ("'{name}'의 버튼 {count}개를 모두 지울까요?", "'{name}' のボタン {count} 個をすべて消去しますか?", "清除 '{name}' 上的全部 {count} 个按钮?"),
    "Cleared all buttons on '{name}'.": ("'{name}'의 버튼을 모두 지웠습니다.", "'{name}' のボタンをすべて消去しました。", "已清除 '{name}' 上的所有按钮。"),
    "{name}: {count} assigned": ("{name}: {count}개 지정", "{name}: {count} 個割り当て", "{name}: 已分配 {count} 个"),
    "AI Auto-Assign complete — {summary}": ("AI 자동 지정 완료 — {summary}", "AI 自動割り当て完了 — {summary}", "AI 自动分配完成 — {summary}"),
    " ({count} hidden/invalid controls blocked)": (" (숨김/잘못된 컨트롤 {count}개 제외)", " (非表示/無効なコントロール {count} 個を除外)", " (已排除 {count} 个隐藏/无效控制器)"),
    "Settings saved.": ("설정을 저장했습니다.", "設定を保存しました。", "设置已保存。"),
    # ---- Canvas ----
    "View reset to 100% (Frame All).": ("보기를 100%로 되돌렸습니다 (전체 보기).", "表示を 100% に戻しました (全体表示)。", "视图已重置为 100% (全部框显)。"),
    "Framed [{names}] at {zoom}% (press A to reset)": ("[{names}]을(를) {zoom}%로 맞췄습니다 (A로 초기화)", "[{names}] を {zoom}% でフレームしました (A でリセット)", "已将 [{names}] 框显为 {zoom}% (按 A 重置)"),
    "Custom {n}": ("사용자 {n}", "カスタム {n}", "自定义 {n}"),
    "Custom button (double-click to edit)": ("사용자 버튼 (더블클릭해 편집)", "カスタムボタン (ダブルクリックで編集)", "自定义按钮 (双击编辑)"),
    "{label} Copy": ("{label} 복사본", "{label} のコピー", "{label} 副本"),
    "{page} · {section}  ({count} assigned)": ("{page} · {section}  ({count}개 지정)", "{page} · {section}  ({count} 個割り当て)", "{page} · {section}  (已分配 {count} 个)"),
    "Zoom: {zoom}%": ("줌: {zoom}%", "ズーム: {zoom}%", "缩放: {zoom}%"),
    "Moving '{label}' — release to place": ("'{label}' 옮기는 중 — 놓으면 배치됩니다", "'{label}' を移動中 — 離すと配置されます", "正在移动 '{label}' — 松开即放置"),
    "'{label}' has no Maya controls assigned yet (double-click to edit).": ("'{label}'에 지정된 Maya 컨트롤이 없습니다 (더블클릭해 편집).", "'{label}' にはまだ Maya のコントロールが割り当てられていません (ダブルクリックで編集)。", "'{label}' 尚未分配 Maya 控制器 (双击编辑)。"),
    "(Unassigned)": ("(지정 안 됨)", "(未割り当て)", "(未分配)"),
    "{label}\nControls: {controls}\nF: Frame Zoom | Ctrl+Drag: Move | Double-Click: Edit | Right-Click: Menu": (
        "{label}\n컨트롤: {controls}\nF: 맞추기 | Ctrl+드래그: 옮기기 | 더블클릭: 편집 | 우클릭: 메뉴",
        "{label}\nコントロール: {controls}\nF: フレーム | Ctrl+ドラッグ: 移動 | ダブルクリック: 編集 | 右クリック: メニュー",
        "{label}\n控制器: {controls}\nF: 框显 | Ctrl+拖动: 移动 | 双击: 编辑 | 右键: 菜单",
    ),
    "Moved '{label}' to ({x}, {y})": ("'{label}'을(를) ({x}, {y})로 옮겼습니다", "'{label}' を ({x}, {y}) に移動しました", "已将 '{label}' 移动到 ({x}, {y})"),
    "Select '{label}' in Maya": ("Maya에서 '{label}' 선택", "Maya で '{label}' を選択", "在 Maya 中选择 '{label}'"),
    "Frame / Zoom Selected  (F)": ("선택 항목 맞추기 / 줌  (F)", "選択項目をフレーム / ズーム  (F)", "框显 / 缩放所选  (F)"),
    "Switch Limb Display: {cur} -> {next}": ("팔다리 표시 전환: {cur} → {next}", "手足の表示を切り替え: {cur} → {next}", "切换肢体显示: {cur} → {next}"),
    "Assign Current Maya Selection": ("현재 Maya 선택 지정", "現在の Maya の選択を割り当て", "分配当前 Maya 选择"),
    "Edit Button...": ("버튼 편집...", "ボタンを編集...", "编辑按钮..."),
    "Duplicate Button": ("버튼 복제", "ボタンを複製", "复制按钮"),
    "Delete Button": ("버튼 삭제", "ボタンを削除", "删除按钮"),
    "Assign Maya Selection to Slot '{label}'": ("Maya 선택을 슬롯 '{label}'에 지정", "Maya の選択をスロット '{label}' に割り当て", "将 Maya 选择分配给槽位 '{label}'"),
    "Create Custom Button Here  (Ctrl+Alt+Click)": ("여기에 사용자 버튼 만들기  (Ctrl+Alt+클릭)", "ここにカスタムボタンを作成  (Ctrl+Alt+クリック)", "在此创建自定义按钮  (Ctrl+Alt+单击)"),
    "Reset Zoom / Frame All  (A)": ("줌 초기화 / 전체 보기  (A)", "ズームをリセット / 全体表示  (A)", "重置缩放 / 全部框显  (A)"),
    # ---- Button editor ----
    "Edit Picker Button — {label}": ("피커 버튼 편집 — {label}", "ピッカーボタンを編集 — {label}", "编辑拾取器按钮 — {label}"),
    "Label:": ("이름:", "ラベル:", "标签:"),
    "One Maya controller name per line (e.g., Head_Ctrl)": ("한 줄에 Maya 컨트롤러 이름 하나 (예: Head_Ctrl)", "1 行に Maya コントローラー名を 1 つ (例: Head_Ctrl)", "每行一个 Maya 控制器名称 (例如 Head_Ctrl)"),
    "Grab Maya Selection": ("Maya 선택 가져오기", "Maya の選択を取得", "获取 Maya 选择"),
    "Append Selection": ("선택 추가", "選択を追加", "追加选择"),
    "Controls:": ("컨트롤:", "コントロール:", "控制器:"),
    "Shape:": ("모양:", "形状:", "形状:"),
    "Rotation:": ("회전:", "回転:", "旋转:"),
    "Color:": ("색:", "色:", "颜色:"),
    "Size (Norm):": ("크기 (비율):", "サイズ (比率):", "尺寸 (比例):"),
    "Tooltip:": ("툴팁:", "ツールチップ:", "提示:"),
    "Select Button Color": ("버튼 색 선택", "ボタンの色を選択", "选择按钮颜色"),
    "No objects are currently selected in Maya.": ("Maya에서 선택한 오브젝트가 없습니다.", "Maya で選択されているオブジェクトがありません。", "Maya 中当前没有选择任何对象。"),
    "Center Gold": ("가운데 금색", "中央ゴールド", "中间金色"),
    "Left Blue": ("왼쪽 파랑", "左ブルー", "左侧蓝色"),
    "Right Green": ("오른쪽 초록", "右グリーン", "右侧绿色"),
    "Root Green": ("루트 초록", "ルートグリーン", "根绿色"),
    "Left PV Cyan": ("왼쪽 PV 청록", "左 PV シアン", "左 PV 青色"),
    "Right PV Lime": ("오른쪽 PV 라임", "右 PV ライム", "右 PV 青柠色"),
    "Switch Purple": ("스위치 보라", "スイッチパープル", "切换紫色"),
    "Maya Blue": ("Maya 파랑", "Maya ブルー", "Maya 蓝色"),
    # Shapes
    "Rounded Rectangle": ("둥근 사각형", "角丸四角形", "圆角矩形"),
    "Head Contour": ("머리 윤곽", "頭の輪郭", "头部轮廓"),
    "Neck Collar": ("목 칼라", "首カラー", "颈部环"),
    "Clavicle Arc (Right)": ("쇄골 호 (오른쪽)", "鎖骨アーク (右)", "锁骨弧 (右)"),
    "Clavicle Arc (Left)": ("쇄골 호 (왼쪽)", "鎖骨アーク (左)", "锁骨弧 (左)"),
    "Chest Plate": ("가슴판", "胸プレート", "胸板"),
    "Spine Segment": ("척추 마디", "背骨セグメント", "脊椎段"),
    "Pelvis / COG Shield": ("골반 / COG 방패", "骨盤 / COG シールド", "骨盆 / COG 盾形"),
    "Limb Capsule (FK Bone)": ("팔다리 캡슐 (FK 본)", "手足カプセル (FK ボーン)", "肢体胶囊 (FK 骨骼)"),
    "IK Hand Cuff (Right)": ("IK 손목 커프 (오른쪽)", "IK ハンドカフ (右)", "IK 手腕套 (右)"),
    "IK Hand Cuff (Left)": ("IK 손목 커프 (왼쪽)", "IK ハンドカフ (左)", "IK 手腕套 (左)"),
    "Wrist Pad": ("손목 패드", "手首パッド", "手腕垫"),
    "Palm Core": ("손바닥", "手のひら", "手掌"),
    "Finger Phalanx": ("손가락 마디", "指の節", "指节"),
    "IK Foot Sole (Right)": ("IK 발바닥 (오른쪽)", "IK 足裏 (右)", "IK 脚底 (右)"),
    "IK Foot Sole (Left)": ("IK 발바닥 (왼쪽)", "IK 足裏 (左)", "IK 脚底 (左)"),
    "Toe Wedge (Right)": ("발가락 쐐기 (오른쪽)", "つま先ウェッジ (右)", "脚趾楔形 (右)"),
    "Toe Wedge (Left)": ("발가락 쐐기 (왼쪽)", "つま先ウェッジ (左)", "脚趾楔形 (左)"),
    "Pole Vector Aim (Right)": ("폴 벡터 조준 (오른쪽)", "ポールベクター (右)", "极向量目标 (右)"),
    "Pole Vector Aim (Left)": ("폴 벡터 조준 (왼쪽)", "ポールベクター (左)", "极向量目标 (左)"),
    "Pole Vector Diamond": ("폴 벡터 다이아몬드", "ポールベクター (ダイヤ)", "极向量菱形"),
    "IK/FK Switch Dial": ("IK/FK 스위치 다이얼", "IK/FK 切り替えダイヤル", "IK/FK 切换盘"),
    "Root Compass Platform": ("루트 나침반 받침", "ルートコンパス台", "根罗盘平台"),
    "Diamond": ("다이아몬드", "ダイヤ", "菱形"),
    "Circle": ("원", "円", "圆形"),
    # ---- AI dialog ----
    "BONE2CTRL Picker — AI Auto-Assign": ("BONE2CTRL 피커 — AI 자동 지정", "BONE2CTRL ピッカー — AI 自動割り当て", "BONE2CTRL 拾取器 — AI 自动分配"),
    "1. Extract Visible NURBS Curve Controllers": ("1. 보이는 NURBS 커브 컨트롤러 추출", "1. 表示中の NURBS カーブコントローラーを抽出", "1. 提取可见的 NURBS 曲线控制器"),
    "Root Controller:": ("루트 컨트롤러:", "ルートコントローラー:", "根控制器:"),
    "Select Root controller in Maya or type name...": ("Maya에서 루트 컨트롤러를 선택하거나 이름 입력...", "Maya でルートコントローラーを選ぶか名前を入力...", "在 Maya 中选择根控制器或输入名称..."),
    "Use Selection": ("선택 사용", "選択を使用", "使用所选"),
    "Extract Curves": ("커브 추출", "カーブを抽出", "提取曲线"),
    "Target Preset:": ("대상 프리셋:", "対象プリセット:", "目标预设:"),
    "Not extracted yet (hidden curves will be excluded).": ("아직 추출하지 않음 (숨긴 커브는 제외됩니다).", "まだ抽出していません (非表示のカーブは除外されます)。", "尚未提取 (隐藏的曲线将被排除)。"),
    "2. Prompt Instruction": ("2. 프롬프트 지시", "2. プロンプト指示", "2. 提示词说明"),
    "Analyze the visible controllers under the selected Root and assign all primary controls to the matching preset slots. Do not include hidden or secondary tweak controllers.": (
        "선택한 루트 아래의 보이는 컨트롤러를 분석해 주요 컨트롤을 모두 맞는 프리셋 슬롯에 지정하세요. 숨긴 컨트롤러나 보조 트윅 컨트롤러는 넣지 마세요.",
        "選択したルート以下の表示中のコントローラーを分析し、主要なコントロールをすべて対応するプリセットスロットに割り当ててください。非表示や補助の微調整コントローラーは含めないでください。",
        "分析所选根下的可见控制器，并将所有主要控制器分配到对应的预设槽位。不要包含隐藏或次要的微调控制器。",
    ),
    "Agent (API Key)": ("에이전트 (API 키)", "エージェント (API キー)", "代理 (API 密钥)"),
    "Local Agent (Codex / Claude / Antigravity)": ("로컬 에이전트 (Codex / Claude / Antigravity)", "ローカルエージェント (Codex / Claude / Antigravity)", "本地代理 (Codex / Claude / Antigravity)"),
    "Chatbot Mode (Prompt -> Code)": ("챗봇 모드 (프롬프트 → 코드)", "チャットボットモード (プロンプト → コード)", "聊天机器人模式 (提示词 → 代码)"),
    "Ready. Extract visible controllers first, then run AI or Chatbot mode.": ("준비됨. 보이는 컨트롤러를 먼저 추출한 다음 AI나 챗봇 모드를 실행하세요.", "準備完了。表示中のコントローラーを先に抽出してから、AI またはチャットボットモードを実行してください。", "就绪。请先提取可见控制器，再运行 AI 或聊天机器人模式。"),
    "Close": ("닫기", "閉じる", "关闭"),
    "Both IK Biped & FK Biped": ("IK 이족 + FK 이족 둘 다", "IK 二足と FK 二足の両方", "IK 双足和 FK 双足"),
    "{name} ({count} slots)": ("{name} (슬롯 {count}개)", "{name} ({count} スロット)", "{name} ({count} 个槽位)"),
    "Provider:": ("제공자:", "プロバイダー:", "提供商:"),
    "Model:": ("모델:", "モデル:", "模型:"),
    "Paste your API key (saved locally in ~/.arugs/settings.json)": ("API 키를 붙여넣으세요 (~/.arugs/settings.json에 로컬 저장)", "API キーを貼り付けてください (~/.arugs/settings.json にローカル保存)", "粘贴您的 API 密钥 (本地保存在 ~/.arugs/settings.json)"),
    "Show": ("보기", "表示", "显示"),
    "API Key:": ("API 키:", "API キー:", "API 密钥:"),
    "Optional custom endpoint (e.g., http://localhost:11434/v1/chat/completions)": ("선택 사항: 사용자 엔드포인트 (예: http://localhost:11434/v1/chat/completions)", "任意のカスタムエンドポイント (例: http://localhost:11434/v1/chat/completions)", "可选的自定义端点 (例如 http://localhost:11434/v1/chat/completions)"),
    "Base URL:": ("기본 URL:", "ベース URL:", "基础 URL:"),
    "Run AI Agent & Auto-Assign": ("AI 에이전트 실행 후 자동 지정", "AI エージェントを実行して自動割り当て", "运行 AI 代理并自动分配"),
    "Detected": ("찾음", "検出", "已检测"),
    "Not on PATH": ("PATH에 없음", "PATH にありません", "不在 PATH 中"),
    "Local Agent:": ("로컬 에이전트:", "ローカルエージェント:", "本地代理:"),
    "Only for Custom CLI — e.g.: my-agent --prompt-file {prompt_file}": ("사용자 CLI 전용 — 예: my-agent --prompt-file {prompt_file}", "カスタム CLI 専用 — 例: my-agent --prompt-file {prompt_file}", "仅用于自定义 CLI — 例如: my-agent --prompt-file {prompt_file}"),
    "Custom Command:": ("사용자 명령:", "カスタムコマンド:", "自定义命令:"),
    "Runs Codex CLI, Claude Code, Antigravity CLI (agy), or any custom local agent asynchronously so Maya stays responsive. Uses your local CLI login with no API key entry needed.": (
        "Codex CLI, Claude Code, Antigravity CLI (agy) 또는 사용자 로컬 에이전트를 백그라운드에서 실행해 Maya가 멈추지 않습니다. 로컬 CLI 로그인을 그대로 쓰므로 API 키가 필요 없습니다.",
        "Codex CLI、Claude Code、Antigravity CLI (agy)、または任意のローカルエージェントを非同期で実行するので Maya は固まりません。ローカル CLI のログインを使うため API キーは不要です。",
        "异步运行 Codex CLI、Claude Code、Antigravity CLI (agy) 或任意本地代理，Maya 不会卡住。使用本地 CLI 登录，无需输入 API 密钥。",
    ),
    "Run Local CLI Agent & Auto-Assign": ("로컬 CLI 에이전트 실행 후 자동 지정", "ローカル CLI エージェントを実行して自動割り当て", "运行本地 CLI 代理并自动分配"),
    "1. Generate & Copy Prompt to Clipboard": ("1. 프롬프트 만들어 클립보드에 복사", "1. プロンプトを生成してクリップボードにコピー", "1. 生成提示词并复制到剪贴板"),
    "Click 'Generate & Copy Prompt' to extract visible controllers and build a ready-to-paste Chatbot prompt.": ("'프롬프트 만들어 복사'를 누르면 보이는 컨트롤러를 추출해 바로 붙여넣을 챗봇 프롬프트를 만듭니다.", "「プロンプトを生成してコピー」を押すと、表示中のコントローラーを抽出し、貼り付け用のプロンプトを作成します。", "单击“生成并复制提示词”以提取可见控制器并生成可直接粘贴的提示词。"),
    "2. Paste the JSON / Python Code Returned by Your Chatbot:": ("2. 챗봇이 돌려준 JSON / Python 코드를 붙여넣으세요:", "2. チャットボットが返した JSON / Python コードを貼り付けてください:", "2. 粘贴聊天机器人返回的 JSON / Python 代码:"),
    "Paste the chatbot output here (JSON, ```json ...```, or Python dict code)...": ("챗봇 출력을 여기에 붙여넣으세요 (JSON, ```json ...```, Python dict 코드)...", "チャットボットの出力をここに貼り付け (JSON、```json ...```、Python dict コード)...", "在此粘贴聊天机器人输出 (JSON、```json ...``` 或 Python dict 代码)..."),
    "Apply Chatbot Code to Picker": ("챗봇 코드를 피커에 적용", "チャットボットのコードをピッカーに適用", "将聊天机器人代码应用到拾取器"),
    "No Root controller selected in Maya.": ("Maya에서 루트 컨트롤러를 선택하지 않았습니다.", "Maya でルートコントローラーが選択されていません。", "未在 Maya 中选择根控制器。"),
    "Extraction failed: {error}": ("추출 실패: {error}", "抽出に失敗しました: {error}", "提取失败: {error}"),
    "Error: {error}": ("오류: {error}", "エラー: {error}", "错误: {error}"),
    "Extracted {count} visible curves ({hidden} hidden excluded).": ("보이는 커브 {count}개를 추출했습니다 (숨긴 {hidden}개 제외).", "表示中のカーブを {count} 個抽出しました (非表示 {hidden} 個を除外)。", "已提取 {count} 条可见曲线 (排除 {hidden} 条隐藏)。"),
    "Visible curves ready. Choose API Agent, Local CLI Agent, or Chatbot Mode.": ("보이는 커브 준비 완료. API 에이전트, 로컬 CLI 에이전트, 챗봇 모드 중 하나를 고르세요.", "表示中のカーブの準備ができました。API エージェント・ローカル CLI エージェント・チャットボットモードから選んでください。", "可见曲线已就绪。请选择 API 代理、本地 CLI 代理或聊天机器人模式。"),
    "Only {count} visible controller(s) found. Select the rig's top Root (or the group that holds all controllers) and make sure the controllers are not hidden, then extract again.": (
        "보이는 컨트롤러가 {count}개뿐입니다. 리그의 최상위 루트(또는 모든 컨트롤러가 들어 있는 그룹)를 선택하고, 컨트롤러가 숨겨져 있지 않은지 확인한 뒤 다시 추출하세요.",
        "表示中のコントローラーが {count} 個しかありません。リグの最上位ルート (またはすべてのコントローラーを含むグループ) を選択し、コントローラーが非表示になっていないか確認してから再抽出してください。",
        "仅找到 {count} 个可见控制器。请选择绑定的顶层根 (或包含所有控制器的组)，并确认控制器没有被隐藏，然后重新提取。",
    ),
    "Selected preset has no template slots.": ("선택한 프리셋에 템플릿 슬롯이 없습니다.", "選択したプリセットにテンプレートスロットがありません。", "所选预设没有模板槽位。"),
    "Calling {provider} ({model})...": ("{provider} ({model}) 호출 중...", "{provider} ({model}) を呼び出し中...", "正在调用 {provider} ({model})..."),
    "Running local agent '{agent}'... please wait.": ("로컬 에이전트 '{agent}' 실행 중... 잠시 기다리세요.", "ローカルエージェント '{agent}' を実行中... お待ちください。", "正在运行本地代理 '{agent}'... 请稍候。"),
    "Copied Chatbot prompt ({count} visible controls) to clipboard! Paste it into ChatGPT / Gemini / Claude, then paste the returned code below.": (
        "챗봇 프롬프트(보이는 컨트롤 {count}개)를 클립보드에 복사했습니다! ChatGPT / Gemini / Claude에 붙여넣은 뒤, 돌려받은 코드를 아래에 붙여넣으세요.",
        "チャットボット用プロンプト (表示中のコントロール {count} 個) をクリップボードにコピーしました! ChatGPT / Gemini / Claude に貼り付け、返ってきたコードを下に貼り付けてください。",
        "已将提示词 ({count} 个可见控制器) 复制到剪贴板! 粘贴到 ChatGPT / Gemini / Claude，然后把返回的代码粘贴到下方。",
    ),
    "Please paste the JSON/code returned by the chatbot first.": ("챗봇이 돌려준 JSON/코드를 먼저 붙여넣으세요.", "チャットボットが返した JSON/コードを先に貼り付けてください。", "请先粘贴聊天机器人返回的 JSON/代码。"),
    "Failed to parse AI output: {error}": ("AI 출력을 해석하지 못했습니다: {error}", "AI の出力を解析できませんでした: {error}", "无法解析 AI 输出: {error}"),
    "AI Error: {error}": ("AI 오류: {error}", "AI エラー: {error}", "AI 错误: {error}"),
    # ---- Save preset ----
    "Save Current Layout as Reusable Preset": ("현재 배치를 프리셋으로 저장", "現在のレイアウトをプリセットとして保存", "将当前布局保存为预设"),
    "e.g., Quadruped IK, Facial Core, Custom Biped": ("예: 사족 IK, 얼굴 기본, 사용자 이족", "例: 四足 IK、フェイシャル基本、カスタム二足", "例如: 四足 IK、面部核心、自定义双足"),
    "Preset Name:": ("프리셋 이름:", "プリセット名:", "预设名称:"),
    "e.g., quadruped_ik (auto-filled if empty)": ("예: quadruped_ik (비우면 자동 입력)", "例: quadruped_ik (空欄なら自動入力)", "例如: quadruped_ik (留空则自动填写)"),
    "Preset ID:": ("프리셋 ID:", "プリセット ID:", "预设 ID:"),
    "Short description for AI prompt guidance": ("AI 프롬프트에 쓰일 짧은 설명", "AI プロンプト用の短い説明", "用于 AI 提示词的简短说明"),
    "Description:": ("설명:", "説明:", "说明:"),
    "Please enter a Preset Name.": ("프리셋 이름을 입력하세요.", "プリセット名を入力してください。", "请输入预设名称。"),
    # ---- Settings ----
    "BONE2CTRL Picker — Settings": ("BONE2CTRL 피커 — 설정", "BONE2CTRL ピッカー — 設定", "BONE2CTRL 拾取器 — 设置"),
    "Automatically reopen the last saved .argus file on launch": ("시작할 때 마지막으로 저장한 .argus 파일 자동으로 열기", "起動時に最後に保存した .argus ファイルを自動で開く", "启动时自动打开上次保存的 .argus 文件"),
    "Sync picker highlight with Maya viewport selection": ("Maya 뷰포트 선택과 피커 강조 맞추기", "Maya ビューポートの選択とピッカーのハイライトを同期", "将拾取器高亮与 Maya 视口选择同步"),
    "Show unassigned preset guide slots on canvas": ("캔버스에 지정 안 된 프리셋 가이드 슬롯 표시", "キャンバスに未割り当てのプリセットガイドスロットを表示", "在画布上显示未分配的预设参考槽位"),
    " sec": (" 초", " 秒", " 秒"),
    "Local Agent Timeout:": ("로컬 에이전트 제한 시간:", "ローカルエージェントのタイムアウト:", "本地代理超时:"),
    # ---- About ----
    "About {title}": ("{title} 정보", "{title} について", "关于 {title}"),
    "Standalone Preview Mode (Mock Maya)": ("단독 미리보기 모드 (모의 Maya)", "スタンドアロンプレビューモード (モック Maya)", "独立预览模式 (模拟 Maya)"),
    # ---- Built-in AI, viewport focus ----
    'AI Agent (API Key)...': ('AI 에이전트 (API 키)...', 'AI エージェント (API キー)...', 'AI 代理 (API 密钥)...'),
    'Built-in AI': ('내장 AI', '内蔵 AI', '内置 AI'),
    'The built-in AI fills the picker: offline, no API key': ('내장 AI가 피커를 채웁니다: 오프라인, API 키 불필요', '内蔵 AI がピッカーを埋めます: オフライン、API キー不要', '内置 AI 自动填充拾取器: 离线运行, 无需 API 密钥'),
    'Runs on this computer. Nothing is sent over the internet.': ('이 컴퓨터에서만 실행됩니다. 인터넷으로 아무것도 보내지 않습니다.', 'このコンピューター上だけで動作します。インターネットには何も送信しません。', '仅在本机运行, 不会通过互联网发送任何内容。'),
    'No API key and no other program is needed. It looks at the names, at the joints every controller moves, and at its place on the body.': ('API 키도 다른 프로그램도 필요 없습니다. 이름, 각 컨트롤러가 움직이는 조인트, 몸에서의 위치를 보고 판단합니다.', 'API キーもほかのプログラムも不要です。名前、各コントローラーが動かすジョイント、体の上での位置から判断します。', '不需要 API 密钥或其他程序。它根据名称、每个控制器带动的关节以及在身体上的位置来判断。'),
    "Make buttons for controllers without a slot (tab 'More')": ("자리가 없는 컨트롤러도 버튼 만들기 ('추가' 탭)", 'スロットのないコントローラーにもボタンを作成 (「その他」タブ)', '为没有插槽的控制器也创建按钮 (“更多”标签页)'),
    'Extra hip, eye, jaw, tail and prop controllers get buttons on a page of their own.': ('보조 골반, 눈, 턱, 꼬리, 소품 컨트롤러의 버튼을 별도 페이지에 만듭니다.', '追加の腰、目、あご、尻尾、小物のコントローラーのボタンを専用ページに作成します。', '额外的髋部、眼睛、下巴、尾巴和道具控制器会在单独的页面上获得按钮。'),
    'Also fill controllers that an IK/FK switch hides now': ('지금 IK/FK 스위치로 숨겨진 컨트롤러도 채우기', 'IK/FK スイッチで今は非表示のコントローラーも埋める', '也填充当前被 IK/FK 开关隐藏的控制器'),
    'Both the IK and the FK buttons work, whatever the rig shows at the moment.': ('리그가 지금 무엇을 보여 주든 IK 버튼과 FK 버튼이 모두 작동합니다.', 'リグの現在の表示に関係なく、IK と FK の両方のボタンが使えます。', '无论绑定当前显示什么, IK 和 FK 按钮都可使用。'),
    'Fill the Picker': ('피커 자동 채우기', 'ピッカーを自動で埋める', '自动填充拾取器'),
    'Button': ('버튼', 'ボタン', '按钮'),
    'Controller': ('컨트롤러', 'コントローラー', '控制器'),
    'Sure': ('확신도', '確信度', '把握度'),
    'Why': ('근거', '根拠', '依据'),
    'Click a row to select the controller in Maya. The doubtful ones come first.': ('행을 클릭하면 Maya에서 컨트롤러가 선택됩니다. 의심스러운 것이 먼저 나옵니다.', '行をクリックすると Maya でコントローラーを選択します。疑わしいものが先に並びます。', '单击某行可在 Maya 中选择该控制器。存疑的排在最前面。'),
    'When you assign a button by hand, the AI remembers it for this rig. The file stays on this computer.': ('버튼을 직접 지정하면 AI가 이 리그에 대해 기억합니다. 파일은 이 컴퓨터에만 저장됩니다.', 'ボタンを手動で割り当てると、AI がこのリグ用に記憶します。ファイルはこのコンピューターにだけ保存されます。', '手动分配按钮后, AI 会为此绑定记住它。文件只保存在本机。'),
    'Forget Corrections': ('기억한 수정 지우기', '修正の記憶を消去', '清除已记住的修正'),
    'Remembered corrections: {count}': ('기억한 수정: {count}개', '記憶した修正: {count} 件', '已记住的修正: {count}'),
    'Forget all {count} corrections? This cannot be undone.': ('기억한 수정 {count}개를 모두 지울까요? 되돌릴 수 없습니다.', '記憶した修正 {count} 件をすべて消去しますか? 元に戻せません。', '清除全部 {count} 条修正? 此操作无法撤销。'),
    'Rig': ('리그', 'リグ', '绑定'),
    'Empty: the AI finds the rig by itself': ('비워 두면 AI가 리그를 직접 찾습니다', '空欄なら AI がリグを自動で探します', '留空则由 AI 自行查找绑定'),
    'Ready. One click fills the picker; Ctrl+Z takes it back.': ('준비됨. 한 번 클릭으로 피커를 채웁니다. Ctrl+Z로 되돌릴 수 있습니다.', '準備完了。ワンクリックでピッカーを埋めます。Ctrl+Z で元に戻せます。', '就绪。单击一次即可填充拾取器, Ctrl+Z 可撤销。'),
    'The picker was not changed.': ('피커를 바꾸지 않았습니다.', 'ピッカーは変更されていません。', '拾取器未更改。'),
    'No visible controllers (curves) were found in the scene.': ('씬에서 보이는 컨트롤러(커브)를 찾지 못했습니다.', 'シーンに表示中のコントローラー (カーブ) が見つかりません。', '场景中未找到可见的控制器 (曲线)。'),
    'Only {count} controller(s) fit this preset. This does not look like a two-legged character, or its controllers are hidden.': ('이 프리셋에 맞는 컨트롤러가 {count}개뿐입니다. 두 발 캐릭터가 아니거나 컨트롤러가 숨겨져 있는 것 같습니다.', 'このプリセットに合うコントローラーは {count} 個だけです。二足キャラクターではないか、コントローラーが非表示のようです。', '只有 {count} 个控制器适合此预设。这似乎不是两足角色, 或其控制器被隐藏。'),
    '{count} buttons filled, {percent}% sure on average ({seconds} s).': ('버튼 {count}개를 채웠습니다. 평균 확신도 {percent}% ({seconds}초).', 'ボタン {count} 個を埋めました。平均確信度 {percent}% ({seconds} 秒)。', '已填充 {count} 个按钮, 平均把握度 {percent}% ({seconds} 秒)。'),
    "{count} more buttons on the 'More' tab.": ("'추가' 탭에 버튼 {count}개를 더 만들었습니다.", '「その他」タブにボタンをさらに {count} 個作成しました。', '在“更多”标签页上另外创建了 {count} 个按钮。'),
    '{count} doubtful: please check the first rows.': ('의심스러운 것 {count}개: 맨 위 행을 확인하세요.', '疑わしいもの {count} 件: 先頭の行を確認してください。', '{count} 个存疑: 请检查最前面的几行。'),
    '{count} from your own corrections.': ('직접 수정한 내용에서 가져온 것 {count}개.', '自分の修正から {count} 件。', '{count} 个来自您自己的修正。'),
    '{count} hidden by an IK/FK switch (option above).': ('IK/FK 스위치로 숨겨진 것 {count}개 (위의 옵션).', 'IK/FK スイッチで非表示のもの {count} 件 (上のオプション)。', '{count} 个被 IK/FK 开关隐藏 (见上方选项)。'),
    'hidden now: {name}': ('지금 숨겨짐: {name}', '現在は非表示: {name}', '当前隐藏: {name}'),
    'the AI cannot read this slot': ('AI가 이 자리의 뜻을 알 수 없음', 'AI がこのスロットの意味を判断できません', 'AI 无法理解此插槽'),
    'no controller fits': ('맞는 컨트롤러 없음', '合うコントローラーなし', '没有合适的控制器'),
    'empty': ('비어 있음', '空', '空'),
    'Done. Wrong button? Select the right controller, right-click the button and assign it: the AI remembers it for this rig.': ('완료. 잘못된 버튼이 있나요? 맞는 컨트롤러를 선택하고 버튼을 오른쪽 클릭해 지정하세요. AI가 이 리그에 대해 기억합니다.', '完了。間違ったボタンがありますか? 正しいコントローラーを選択し、ボタンを右クリックして割り当ててください。AI がこのリグ用に記憶します。', '完成。有错误的按钮? 选择正确的控制器, 右键单击按钮并分配: AI 会为此绑定记住它。'),
    'name': ('이름', '名前', '名称'),
    'what it moves': ('움직이는 대상', '動かす対象', '带动的部位'),
    'position': ('위치', '位置', '位置'),
    'place in the chain': ('체인에서의 순서', 'チェーン内の順番', '在链中的顺序'),
    'BONE2CTRL rig': ('BONE2CTRL 리그', 'BONE2CTRL リグ', 'BONE2CTRL 绑定'),
    'your correction': ('직접 수정', '自分の修正', '您的修正'),
    'More': ('추가', 'その他', '更多'),
    # ---- Foot page, Auto Assign, AI menu ----
    "A&I": ("AI(&I)", "AI(&I)", "AI(&I)"),
    "Auto Assign": ("자동 지정", "自動割り当て", "自动分配"),
    "AI Assign (Report and Options)...": ("AI 지정 (결과표와 옵션)...", "AI 割り当て (結果とオプション)...", "AI 分配 (结果与选项)..."),
    "The built-in AI finds the controllers of the character and makes the buttons: one click, offline. Select a control first when the scene has several characters.": ("내장 AI가 캐릭터의 컨트롤러를 찾아 버튼을 만듭니다. 한 번만 누르면 되고 인터넷이 필요 없습니다. 씬에 캐릭터가 여럿이면 원하는 캐릭터의 컨트롤러를 먼저 선택하세요.", "内蔵 AI がキャラクターのコントローラーを探してボタンを作ります。1 クリックで、ネット接続は不要です。シーンに複数のキャラクターがいるときは、先に目的のキャラクターのコントローラーを選択してください。", "内置 AI 会找出角色的控制器并生成按钮。只需点击一次，无需联网。场景中有多个角色时，请先选择目标角色的控制器。"),
    "{count} doubtful: see AI > AI Assign.": ("확실하지 않은 것 {count}개: AI > AI 지정에서 확인하세요.", "不確かなもの {count} 個: AI > AI 割り当て で確認してください。", "有 {count} 个不确定：请在 AI > AI 分配 中查看。"),
    "{label} has no {mode} controllers on this picker.": ("{label}: 이 피커에는 {mode} 컨트롤러가 없습니다.", "{label}: このピッカーに {mode} コントローラーはありません。", "{label}: 此拾取器中没有 {mode} 控制器。"),
    "Foot": ("발", "足", "脚部"),
    "RIGHT FOOT": ("오른발", "右足", "右脚"),
    "LEFT FOOT": ("왼발", "左足", "左脚"),
    "RIGHT HAND": ("오른손", "右手", "右手"),
    "LEFT HAND": ("왼손", "左手", "左手"),
    "This character has no hand controllers.": ("이 캐릭터에는 손 컨트롤러가 없습니다.", "このキャラクターには手のコントローラーがありません。", "此角色没有手部控制器。"),
    "This character has no controllers of its own for the heel, ball or toes.": ("이 캐릭터에는 뒤꿈치, 앞꿈치, 발가락용 컨트롤러가 따로 없습니다.", "このキャラクターには、かかと・拇指球・足指専用のコントローラーがありません。", "此角色没有单独的脚跟、前脚掌或脚趾控制器。"),
    "(not in this scene)": ("(이 씬에 없음)", "(このシーンにありません)", "(不在此场景中)"),
    "Preset Slot: {label}\n{description}\nUse Auto Assign, or Right-Click to assign Maya selection manually.": ("프리셋 슬롯: {label}\n{description}\n자동 지정을 쓰거나, 우클릭해서 Maya 선택을 직접 지정하세요.", "プリセットスロット: {label}\n{description}\n自動割り当てを使うか、右クリックで Maya の選択を手動で割り当てます。", "预设槽位: {label}\n{description}\n请使用自动分配，或右键单击手动分配 Maya 选择。"),
    "Viewport first: while the mouse is over Maya's viewport, it gets the keyboard and shows in front": ("뷰포트 우선: 마우스가 Maya 뷰포트 위에 있으면 뷰포트가 키보드를 받고 앞에 보입니다", "ビューポート優先: マウスが Maya のビューポート上にある間、ビューポートがキー入力を受け、手前に見えます", "视口优先：鼠标位于 Maya 视口上时，视口接收键盘输入并显示在前面"),
    "COG Belt": ("COG 벨트", "COG ベルト", "COG 腰带"),
    "Toe Tip Arc (Left)": ("발끝 호 (왼쪽)", "つま先アーク (左)", "脚尖弧 (左)"),
    "Toe Tip Arc (Right)": ("발끝 호 (오른쪽)", "つま先アーク (右)", "脚尖弧 (右)"),
    "Ball Pad": ("앞꿈치 패드", "拇指球パッド", "前脚掌垫"),
    "Foot Edge (bulge left)": ("발 옆면 (왼쪽 볼록)", "足の側面 (左にふくらむ)", "脚侧边 (向左凸)"),
    "Foot Edge (bulge right)": ("발 옆면 (오른쪽 볼록)", "足の側面 (右にふくらむ)", "脚侧边 (向右凸)"),
    "Heel Cup": ("뒤꿈치 컵", "ヒールカップ", "脚跟杯"),
    "The hot keys work at once. The picker window keeps its place and its look, it is only behind Maya's window. Move the mouse to the part that still shows, or to the small Picker tab when nothing shows, and it is in front again.": ("단축키가 바로 먹습니다. 피커 창은 위치도 모습도 그대로이고 Maya 창 뒤에 있을 뿐입니다. 보이는 부분에 마우스를 올리면 다시 앞으로 옵니다. 완전히 가려졌을 때는 작은 '피커' 탭에 마우스를 올리세요.", "ホットキーがすぐに効きます。ピッカーは位置も見た目もそのままで、Maya のウィンドウの後ろにあるだけです。見えている部分にマウスを乗せると前に戻ります。完全に隠れたときは小さな「ピッカー」タブにマウスを乗せてください。", "快捷键立即生效。拾取器的位置和外观不变，只是位于 Maya 窗口后面。将鼠标移到露出的部分即可回到前面；完全被遮住时，请移到小的“拾取器”标签上。"),
    "Picker": ("피커", "ピッカー", "拾取器"),
    "Move the mouse here to bring the picker back to the front": ("마우스를 올리면 피커가 다시 앞으로 옵니다", "マウスを乗せるとピッカーが前に戻ります", "将鼠标移到此处，拾取器会回到前面"),
    "ABOUT_HTML": (
        "<p>Autodesk Maya (2022–2027)용 AI 보조 애니메이션 피커입니다.</p>"
        "<p><b>실행 환경:</b> {runtime}<br><b>파일 형식:</b> <code>.argus</code></p><hr>"
        "<p><b>마우스 · 키보드 단축키</b></p><ul>"
        "<li><b>왼쪽 클릭</b>: Maya에서 컨트롤러 선택</li>"
        "<li><b>Shift + 왼쪽 클릭</b>: 선택 토글 / 추가</li>"
        "<li><b>빈 곳 왼쪽 드래그</b>: 사각형으로 여러 버튼 선택</li>"
        "<li><b>F</b>: 선택한 컨트롤러로 자동 줌</li>"
        "<li><b>A</b>: 줌 초기화 / 전체 보기 (100%)</li>"
        "<li><b>마우스 휠 / Alt + 오른쪽 드래그</b>: 확대 · 축소</li>"
        "<li><b>가운데 버튼 드래그</b>: 캔버스 이동</li>"
        "<li><b>Ctrl + Alt + 왼쪽 클릭</b>: 사용자 피커 버튼 만들기</li>"
        "<li><b>Ctrl + 왼쪽 클릭 + 드래그</b>: 피커 버튼 옮기기</li>"
        "<li><b>더블클릭</b>: 버튼 이름, 컨트롤, 색, 크기 편집</li>"
        "<li><b>오른쪽 클릭</b>: 빠른 수동 지정 메뉴</li>"
        "<li><b>Delete / Backspace</b>: 선택한 버튼 삭제</li></ul>",
        "<p>Autodesk Maya (2022–2027) 用の AI 支援アニメーションピッカーです。</p>"
        "<p><b>実行環境:</b> {runtime}<br><b>ファイル形式:</b> <code>.argus</code></p><hr>"
        "<p><b>マウス・キーボードのショートカット</b></p><ul>"
        "<li><b>左クリック</b>: Maya でコントローラーを選択</li>"
        "<li><b>Shift + 左クリック</b>: 選択の切り替え / 追加</li>"
        "<li><b>空白を左ドラッグ</b>: 矩形で複数のボタンを選択</li>"
        "<li><b>F</b>: 選択したコントローラーに自動ズーム</li>"
        "<li><b>A</b>: ズームをリセット / 全体表示 (100%)</li>"
        "<li><b>マウスホイール / Alt + 右ドラッグ</b>: ズームイン・アウト</li>"
        "<li><b>中ボタンドラッグ</b>: キャンバスをパン</li>"
        "<li><b>Ctrl + Alt + 左クリック</b>: カスタムボタンを作成</li>"
        "<li><b>Ctrl + 左クリック + ドラッグ</b>: ボタンを移動</li>"
        "<li><b>ダブルクリック</b>: ラベル・コントロール・色・サイズを編集</li>"
        "<li><b>右クリック</b>: 手動割り当て用のメニュー</li>"
        "<li><b>Delete / Backspace</b>: 選択したボタンを削除</li></ul>",
        "<p>适用于 Autodesk Maya (2022–2027) 的 AI 辅助动画拾取器。</p>"
        "<p><b>运行环境:</b> {runtime}<br><b>文件格式:</b> <code>.argus</code></p><hr>"
        "<p><b>鼠标与键盘快捷键</b></p><ul>"
        "<li><b>左键单击</b>: 在 Maya 中选择控制器</li>"
        "<li><b>Shift + 左键单击</b>: 切换 / 添加选择</li>"
        "<li><b>空白处左键拖动</b>: 框选多个按钮</li>"
        "<li><b>F</b>: 自动缩放到所选控制器</li>"
        "<li><b>A</b>: 重置缩放 / 全部框显 (100%)</li>"
        "<li><b>鼠标滚轮 / Alt + 右键拖动</b>: 放大与缩小</li>"
        "<li><b>中键拖动</b>: 平移画布</li>"
        "<li><b>Ctrl + Alt + 左键单击</b>: 创建自定义按钮</li>"
        "<li><b>Ctrl + 左键单击 + 拖动</b>: 移动按钮</li>"
        "<li><b>双击</b>: 编辑按钮标签、控制器、颜色和尺寸</li>"
        "<li><b>右键单击</b>: 快速手动分配菜单</li>"
        "<li><b>Delete / Backspace</b>: 删除所选按钮</li></ul>",
    ),
}

# English text for the HTML key above.
_EN_SPECIAL = {
    "ABOUT_HTML": (
        "<p>AI-Assisted Animation Picker Plugin for Autodesk Maya (2022–2027).</p>"
        "<p><b>Runtime:</b> {runtime}<br><b>File Format:</b> <code>.argus</code></p><hr>"
        "<p><b>Mouse &amp; Keyboard Shortcuts</b></p><ul>"
        "<li><b>Left Click</b>: Select controller in Maya</li>"
        "<li><b>Shift + Left Click</b>: Toggle / add controller selection</li>"
        "<li><b>Left Drag (Empty Space)</b>: Marquee multi-select buttons</li>"
        "<li><b>F</b>: Auto-zoom &amp; frame selected controller(s)</li>"
        "<li><b>A</b>: Reset zoom / Frame all (100%)</li>"
        "<li><b>Mouse Wheel / Alt + Right Drag</b>: Zoom in &amp; out</li>"
        "<li><b>Middle Mouse Drag (MMB)</b>: Pan canvas</li>"
        "<li><b>Ctrl + Alt + Left Click</b>: Create custom picker button</li>"
        "<li><b>Ctrl + Left Click + Drag</b>: Move picker button position</li>"
        "<li><b>Double Click</b>: Edit button label, controls, color, and size</li>"
        "<li><b>Right Click</b>: Context menu for quick manual assignment</li>"
        "<li><b>Delete / Backspace</b>: Delete selected button(s)</li></ul>"
    ),
}


def t_html(key: str, **kwargs) -> str:
    """Like t(), for long HTML blocks whose English text lives in _EN_SPECIAL."""
    lang = _lang()
    text = _EN_SPECIAL[key]
    if lang in _IDX and key in TR:
        text = TR[key][_IDX[lang]] or text
    return text.format(**kwargs) if kwargs else text
