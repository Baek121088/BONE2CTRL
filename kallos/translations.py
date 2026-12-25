# -*- coding: utf-8 -*-
"""UI translations: {english source text: (Korean, Japanese, Simplified Chinese)}.

Keys must match the English text passed to i18n.T() exactly. A missing key falls back
to English. Placeholders such as {} keep their order in every language.
"""

TR = {
    'Delete only conflicting MMD twist / helper / eye expressions + reset the bones they drove to Rotate (0,0,0) (no bones deleted)': (
        '충돌하는 MMD 트위스트 / 보조 / 눈 Expression만 삭제 + 구동되던 본을 Rotate (0,0,0)으로 초기화 (본은 삭제하지 않음)',
        '競合する MMD 捩じり / 補助 / 目の Expression のみ削除 + 駆動されていたボーンを Rotate (0,0,0) にリセット (ボーンは削除しない)',
        '仅删除冲突的 MMD 扭转 / 辅助 / 眼睛 Expression + 将被驱动的骨骼重置为 Rotate (0,0,0)（不删除骨骼）'),
    'Move weights, then delete D-bones + conflicting expressions': (
        '웨이트 이관 후 D-본 + 충돌 Expression 삭제',
        'ウェイトを移してから D ボーン + 競合 Expression を削除',
        '转移权重后删除 D 骨骼 + 冲突的 Expression'),
    'Keep skinned D-bones · clean up unskinned duplicate leg / IK bones + arm twist / conflicting expressions (0% weight loss)': (
        '스킨된 D-본 유지 · 스킨 없는 중복 다리 / IK 본 + 팔 트위스트 / 충돌 Expression 정리 (웨이트 손실 0%)',
        'スキン済み D ボーンを維持 · スキンなしの重複脚 / IK ボーン + 腕捩じり / 競合 Expression を整理 (ウェイト損失 0%)',
        '保留已蒙皮的 D 骨骼 · 清理未蒙皮的重复腿 / IK 骨骼 + 手臂扭转 / 冲突 Expression（权重损失 0%）'),
    'Keep skinned regular leg bones · clean up unskinned D-bones / IK bones + arm twist / conflicting expressions (0% weight loss)': (
        '스킨된 일반 다리 본 유지 · 스킨 없는 D-본 / IK 본 + 팔 트위스트 / 충돌 Expression 정리 (웨이트 손실 0%)',
        'スキン済みの通常脚ボーンを維持 · スキンなし D ボーン / IK ボーン + 腕捩じり / 競合 Expression を整理 (ウェイト損失 0%)',
        '保留已蒙皮的普通腿骨骼 · 清理未蒙皮的 D 骨骼 / IK 骨骼 + 手臂扭转 / 冲突 Expression（权重损失 0%）'),
    'Importing model…': (
        '모델 가져오는 중…',
        'モデルを読み込み中…',
        '正在导入模型…'),
    'Checking and repairing textures…': (
        '텍스처 진단 · 복구 중…',
        'テクスチャを診断 · 修復中…',
        '正在检查并修复贴图…'),
    'Import done': (
        '가져오기 완료',
        '読み込み完了',
        '导入完成'),
    'Applying scale…': (
        '배율 적용 중…',
        'スケールを適用中…',
        '正在应用缩放…'),
    'Checking the {} plug-in…': (
        '{} 플러그인 확인 중…',
        '{} プラグインを確認中…',
        '正在检查 {} 插件…'),
    'The Alembic import command (AbcImport) was not found.': (
        'Alembic 가져오기 명령(AbcImport)을 찾을 수 없습니다.',
        'Alembic 読み込みコマンド (AbcImport) が見つかりません。',
        '找不到 Alembic 导入命令 (AbcImport)。'),
    'The file is large: only the first {} MB were scanned for texture references.': (
        '파일이 커서 앞부분 {} MB만 텍스처 참조를 검사했습니다.',
        'ファイルが大きいため、先頭 {} MB のみテクスチャ参照を検査しました。',
        '文件较大，仅扫描了前 {} MB 的贴图引用。'),
    'No Maya translator (plug-in) can read the "{}" format.': (
        "'{}' 형식을 읽을 수 있는 Maya 변환기(플러그인)가 없습니다.",
        "'{}' 形式を読める Maya トランスレーター (プラグイン) がありません。",
        '没有可读取“{}”格式的 Maya 转换器（插件）。'),
    'Cannot load the Maya plug-in "{}": {}': (
        "Maya 플러그인 '{}'을(를) 불러올 수 없습니다: {}",
        "Maya プラグイン '{}' を読み込めません: {}",
        '无法加载 Maya 插件“{}”：{}'),
    'Import': (
        '가져오기',
        '読み込み',
        '导入'),
    'Model file': (
        '모델 파일',
        'モデルファイル',
        '模型文件'),
    'Drop a PMX / PMD / X / FBX / OBJ / USD / ABC … file on this tab': (
        'PMX / PMD / X / FBX / OBJ / USD / ABC … 파일을 이 탭에 놓으세요',
        'PMX / PMD / X / FBX / OBJ / USD / ABC … ファイルをこのタブにドロップ',
        '将 PMX / PMD / X / FBX / OBJ / USD / ABC … 文件拖到此页'),
    'Browse': (
        '찾아보기',
        '参照',
        '浏览'),
    'Inspect model': (
        '모델 검사',
        'モデルを検査',
        '检查模型'),
    'Inspect a model to see its vertices, materials, bones and morphs (MMD) or its format and texture references (other formats).': (
        '모델을 검사하면 정점, 재질, 본과 모프(MMD) 또는 형식과 텍스처 참조(기타 형식)를 보여줍니다.',
        'モデルを検査すると、頂点・材質・ボーン・モーフ (MMD) または形式とテクスチャ参照 (その他の形式) を表示します。',
        '检查模型后会显示顶点、材质、骨骼和变形（MMD），或格式与贴图引用（其他格式）。'),
    'Import settings': (
        '가져오기 설정',
        '読み込み設定',
        '导入设置'),
    'Scale': (
        '배율',
        'スケール',
        '缩放'),
    'Shader (MMD)': (
        '셰이더 (MMD)',
        'シェーダー (MMD)',
        '着色器 (MMD)'),
    'Legacy text encoding for PMD. PMX uses the UTF encoding in its file header.': (
        'PMD의 레거시 문자 인코딩. PMX는 파일 헤더의 UTF 인코딩을 사용합니다.',
        'PMD のレガシー文字コード。PMX はファイルヘッダーの UTF エンコードを使います。',
        'PMD 的旧式文字编码。PMX 使用文件头中的 UTF 编码。'),
    'PMD encoding': (
        'PMD 인코딩',
        'PMD 文字コード',
        'PMD 编码'),
    'Joints and skin weights': (
        '조인트와 스킨 웨이트',
        'ジョイントとスキンウェイト',
        '关节与蒙皮权重'),
    'Vertex morphs → blendShape': (
        '정점 모프 → blendShape',
        '頂点モーフ → blendShape',
        '顶点变形 → blendShape'),
    'Split mesh by material (legacy: no rig or morphs)': (
        '재질별 메시 분리 (구버전 기능: 리그 · 모프 없음)',
        '材質ごとにメッシュを分割 (旧機能: リグ · モーフなし)',
        '按材质拆分网格（旧功能：无绑定与变形）'),
    'Texture recovery': (
        '텍스처 복구',
        'テクスチャ復旧',
        '贴图修复'),
    'Extra search folders · separate several with ;': (
        '추가 검색 폴더 · 여러 개는 ; 로 구분',
        '追加の検索フォルダー · 複数は ; で区切る',
        '额外搜索文件夹 · 多个用 ; 分隔'),
    'Search folders': (
        '검색 폴더',
        '検索フォルダー',
        '搜索文件夹'),
    'Empty = Windows temp folder / needs an ASCII path': (
        '비우면 Windows 임시 폴더 / ASCII 경로 필요',
        '空欄 = Windows 一時フォルダー / ASCII パスが必要',
        '留空 = Windows 临时文件夹 / 需要 ASCII 路径'),
    'Cache folder': (
        '캐시 폴더',
        'キャッシュフォルダー',
        '缓存文件夹'),
    'Link non-ASCII paths through a verified ASCII cache': (
        '비 ASCII 경로를 검증된 ASCII 캐시로 연결',
        '非 ASCII パスを検証済み ASCII キャッシュ経由でリンク',
        '通过已验证的 ASCII 缓存链接非 ASCII 路径'),
    'Import into Maya': (
        'Maya로 가져오기',
        'Maya に読み込む',
        '导入到 Maya'),
    'Texture check': (
        '텍스처 진단',
        'テクスチャ診断',
        '贴图检查'),
    'Export / Tools': (
        '내보내기 / 도구',
        '書き出し / ツール',
        '导出 / 工具'),
    'Export every mesh in the scene': (
        '장면의 모든 메시 내보내기',
        'シーンのすべてのメッシュを書き出す',
        '导出场景中所有网格'),
    'Copy textures too (safe with same-name files)': (
        '텍스처도 복사 (같은 이름 파일도 안전)',
        'テクスチャもコピー (同名ファイルも安全)',
        '同时复制贴图（同名文件也安全）'),
    'Include joints': (
        '조인트 포함',
        'ジョイントを含める',
        '包含关节'),
    'Include blendShapes': (
        'blendShape 포함',
        'blendShape を含める',
        '包含 blendShape'),
    'Include materials': (
        '재질 포함',
        '材質を含める',
        '包含材质'),
    'Progress log and error details': (
        '진행 기록과 오류 상세',
        '進行ログとエラー詳細',
        '进度日志与错误详情'),
    'Ready · your original model and textures are never changed.': (
        '준비됨 · 원본 모델과 텍스처는 절대 변경하지 않습니다.',
        '準備完了 · 元のモデルとテクスチャは変更しません。',
        '就绪 · 不会修改原始模型和贴图。'),
    'Failed · see the error details on the Export / Tools tab.': (
        '실패 · 내보내기 / 도구 탭에서 오류 상세를 확인하세요.',
        '失敗 · 「書き出し / ツール」タブでエラー詳細を確認してください。',
        '失败 · 请在“导出 / 工具”页查看错误详情。'),
    'Choose a model': (
        '모델 선택',
        'モデルを選択',
        '选择模型'),
    'Inspecting model and textures…': (
        '모델과 텍스처 검사 중…',
        'モデルとテクスチャを検査中…',
        '正在检查模型和贴图…'),
    'Inspection done · check the paths on the Texture check tab.': (
        '검사 완료 · 텍스처 진단 탭에서 경로를 확인하세요.',
        '検査完了 · 「テクスチャ診断」タブでパスを確認してください。',
        '检查完成 · 请在“贴图检查”页确认路径。'),
    'Reading model…': (
        '모델 읽는 중…',
        'モデルを読み込み中…',
        '正在读取模型…'),
    'Import done · check unresolved items on the Texture check tab.': (
        '가져오기 완료 · 텍스처 진단 탭에서 미해결 항목을 확인하세요.',
        '読み込み完了 · 「テクスチャ診断」タブで未解決の項目を確認してください。',
        '导入完成 · 请在“贴图检查”页查看未解决的项目。'),
    'Choose the file for this texture': (
        '이 텍스처에 사용할 파일 선택',
        'このテクスチャに使うファイルを選択',
        '选择此贴图使用的文件'),
    'Save texture report': (
        '텍스처 진단 저장',
        'テクスチャ診断を保存',
        '保存贴图检查报告'),
    'Export PMX': (
        'PMX 내보내기',
        'PMX 書き出し',
        '导出 PMX'),
    'Default material': (
        '기본 재질',
        'デフォルト材質',
        '默认材质'),
    'When several files match, none is picked automatically. Scene check and repair only touch nodes imported with MMD Studio (any format).': (
        '일치하는 파일이 여러 개면 자동으로 고르지 않습니다. 장면 검사와 복구는 MMD Studio로 가져온 노드(모든 형식)만 다룹니다.',
        '一致するファイルが複数ある場合は自動選択しません。シーン検査と修復は MMD Studio で読み込んだノード (全形式) のみが対象です。',
        '匹配到多个文件时不会自动选择。场景检查与修复仅处理通过 MMD Studio 导入的节点（任意格式）。'),
    'Status': (
        '상태',
        '状態',
        '状态'),
    'Original texture': (
        '원본 텍스처',
        '元のテクスチャ',
        '原始贴图'),
    'Link / diagnosis': (
        '연결 / 진단',
        'リンク / 診断',
        '链接 / 诊断'),
    'Check scene': (
        '장면 검사',
        'シーン検査',
        '检查场景'),
    'Auto repair': (
        '자동 복구',
        '自動修復',
        '自动修复'),
    'Assign file…': (
        '파일 지정…',
        'ファイルを指定…',
        '指定文件…'),
    'Save report (JSON)': (
        '진단 저장 (JSON)',
        '診断を保存 (JSON)',
        '保存报告 (JSON)'),
    'The classic PMX exporter and Human IK tools. Export adds a template root bone.': (
        '기존 PMX 내보내기와 Human IK 도구입니다. 내보내기 시 템플릿 루트 본이 추가됩니다.',
        '従来の PMX 書き出しと Human IK ツール。書き出し時にテンプレートのルートボーンが追加されます。',
        '经典的 PMX 导出器与 Human IK 工具。导出时会添加模板根骨骼。'),
    'Export PMX…': (
        'PMX 내보내기…',
        'PMX 書き出し…',
        '导出 PMX…'),
    'Open Human IK tools': (
        'Human IK 도구 열기',
        'Human IK ツールを開く',
        '打开 Human IK 工具'),
    'Run Check scene first, then select a file node row.': (
        '먼저 장면 검사를 실행한 뒤 파일 노드 행을 선택하세요.',
        '先にシーン検査を実行し、ファイルノードの行を選択してください。',
        '请先运行“检查场景”，再选择一个文件节点行。'),
    'Exporting PMX…': (
        'PMX 내보내는 중…',
        'PMX を書き出し中…',
        '正在导出 PMX…'),
    'PMX export done': (
        'PMX 내보내기 완료',
        'PMX 書き出し完了',
        'PMX 导出完成'),
    'geometry, rig and texture check': (
        '지오메트리, 리그, 텍스처 진단',
        'ジオメトリ · リグ · テクスチャ診断',
        '几何体、绑定与贴图检查'),
    '{name}\nFormat {format}  ·  {size_mb:,.1f} MB\n{textures} texture references (confirm with Check scene after import)': (
        '{name}\n형식 {format}  ·  {size_mb:,.1f} MB\n텍스처 참조 {textures}개 (가져온 뒤 장면 검사로 최종 확인)',
        '{name}\n形式 {format}  ·  {size_mb:,.1f} MB\nテクスチャ参照 {textures} 件 (読み込み後にシーン検査で確認)',
        '{name}\n格式 {format}  ·  {size_mb:,.1f} MB\n贴图引用 {textures} 个（导入后用“检查场景”确认）'),
    "{} file: imported with Maya's own translator. Shaders, joints and morphs stay as in the file; only scale and texture recovery are applied.": (
        '{} 파일: Maya 기본 변환기로 가져옵니다. 셰이더 · 조인트 · 모프는 파일 그대로 유지되고, 배율과 텍스처 복구만 적용됩니다.',
        '{} ファイル: Maya 標準のトランスレーターで読み込みます。シェーダー · ジョイント · モーフはファイルのまま、スケールとテクスチャ復旧のみ適用します。',
        '{} 文件：使用 Maya 自带转换器导入。着色器、关节和变形保持文件原样，仅应用缩放与贴图修复。'),
    '{name}\nVertices {vertices:,}  ·  Faces {faces:,}  ·  Materials {materials}\nBones {bones}  ·  Morphs {morphs}': (
        '{name}\n정점 {vertices:,}  ·  면 {faces:,}  ·  재질 {materials}\n본 {bones}  ·  모프 {morphs}',
        '{name}\n頂点 {vertices:,}  ·  面 {faces:,}  ·  材質 {materials}\nボーン {bones}  ·  モーフ {morphs}',
        '{name}\n顶点 {vertices:,}  ·  面 {faces:,}  ·  材质 {materials}\n骨骼 {bones}  ·  变形 {morphs}'),
    ' ({} UDIM textures were left as they are)': (
        ' (UDIM 텍스처 {}개는 경로를 그대로 두었습니다)',
        ' (UDIM テクスチャ {} 件はパスをそのままにしました)',
        '（{} 个 UDIM 贴图保持原路径）'),
    '{} scene textures · {} problems': (
        '장면 텍스처 {}개 · 문제 {}개',
        'シーンのテクスチャ {} 件 · 問題 {} 件',
        '场景贴图 {} 个 · 问题 {} 个'),
    'chest = common parent of both arms': (
        '가슴 = 양팔의 공통 부모',
        '胸 = 両腕の共通の親',
        '胸部 = 双臂的共同父级'),
    'pelvis = common parent of both legs': (
        '골반 = 양다리의 공통 부모',
        '骨盤 = 両脚の共通の親',
        '骨盆 = 双腿的共同父级'),
    'Chest joint not found: the arms were not detected and no name matched. Pick Waist and Chest yourself.': (
        '가슴 조인트를 찾지 못했습니다: 팔이 감지되지 않았고 이름도 맞지 않습니다. 허리와 가슴을 직접 지정하세요.',
        '胸ジョイントが見つかりません: 腕が検出されず、名前も一致しません。腰と胸を手動で指定してください。',
        '未找到胸部关节：没有检测到手臂，名称也不匹配。请手动指定腰部和胸部。'),
    'The detected pelvis sits under the chest in the hierarchy; ignoring it.': (
        '감지된 골반이 가슴 아래 계층에 있어 무시합니다.',
        '検出された骨盤が胸の子階層にあるため無視します。',
        '检测到的骨盆位于胸部层级之下，已忽略。'),
    'Waist joint not found. Pick it yourself.': (
        '허리 조인트를 찾지 못했습니다. 직접 지정하세요.',
        '腰ジョイントが見つかりません。手動で指定してください。',
        '未找到腰部关节，请手动指定。'),
    'Pelvis = waist (legs attach to the waist, standard / Mixamo type)': (
        '골반 = 허리 (다리가 허리에 바로 붙음, 표준 / Mixamo 형)',
        '骨盤 = 腰 (脚が腰に直接付く、標準 / Mixamo 型)',
        '骨盆 = 腰部（腿直接连在腰部，标准 / Mixamo 型）'),
    'The chest is lower than the waist; detection may be wrong.': (
        '가슴이 허리보다 낮습니다. 감지가 잘못됐을 수 있습니다.',
        '胸が腰より低い位置にあります。検出が誤っている可能性があります。',
        '胸部低于腰部，检测结果可能有误。'),
    'Arms not detected, so the chest was found by name. Please check it.': (
        '팔이 감지되지 않아 이름으로 가슴을 찾았습니다. 결과를 확인하세요.',
        '腕が検出されなかったため、名前で胸を見つけました。確認してください。',
        '未检测到手臂，已按名称找到胸部，请确认。'),
    'Waist / Chest joint is not valid. Run Detect first.': (
        '허리 / 가슴 조인트가 올바르지 않습니다. 먼저 자동 감지를 실행하세요.',
        '腰 / 胸ジョイントが正しくありません。先に自動検出を実行してください。',
        '腰部 / 胸部关节无效，请先运行自动检测。'),
    'Chest is not below Waist (check the order waist → chest).': (
        '가슴이 허리 아래 계층에 없습니다 (허리 → 가슴 순서 확인).',
        '胸が腰の子階層にありません (腰 → 胸の順序を確認)。',
        '胸部不在腰部之下（请检查 腰部 → 胸部 的顺序）。'),
    'Spine rig data is incomplete. Please rebuild.': (
        '척추 리그 데이터가 불완전합니다. 다시 빌드하세요.',
        '背骨リグのデータが不完全です。再ビルドしてください。',
        '脊椎绑定数据不完整，请重新生成。'),
    'Chest space constraint not found. Please rebuild.': (
        '가슴 공간 constraint를 찾지 못했습니다. 다시 빌드하세요.',
        '胸スペースのコンストレイントが見つかりません。再ビルドしてください。',
        '未找到胸部空间约束，请重新生成。'),
    'Chest space target not found. Please rebuild.': (
        '가슴 공간 대상을 찾지 못했습니다. 다시 빌드하세요.',
        '胸スペースのターゲットが見つかりません。再ビルドしてください。',
        '未找到胸部空间目标，请重新生成。'),
    'Waist: {}': (
        '허리: {}',
        '腰: {}',
        '腰部：{}'),
    'Spine chain ({}): {}': (
        '척추 체인 ({}개): {}',
        '背骨チェーン ({} 個): {}',
        '脊椎链（{} 节）：{}'),
    'Neck: {}': (
        '목: {}',
        '首: {}',
        '颈部：{}'),
    'none (end point estimated from the chest)': (
        '없음 (가슴 방향으로 끝점 추정)',
        'なし (胸の向きから終点を推定)',
        '无（根据胸部方向估算终点）'),
    'Detected by: {}': (
        '감지 방식: {}',
        '検出方法: {}',
        '检测方式：{}'),
    'No existing FK controls → new ones are made': (
        '기존 FK 컨트롤러 없음 → 새로 만듭니다',
        '既存の FK コントローラーなし → 新しく作成します',
        '没有现有 FK 控制器 → 将新建'),
    'Pelvis (leg parent): {}  ← side branch of the waist (MMD 下半身 type)': (
        '골반 (다리 부모): {}  ← 허리의 옆 가지 (MMD 下半身 형)',
        '骨盤 (脚の親): {}  ← 腰の横の枝 (MMD 下半身 型)',
        '骨盆（腿的父级）：{}  ← 腰部的旁支（MMD 下半身 型）'),
    'Only {} spine joint(s): the IK curve is simple (mostly FK + chest IK).': (
        '척추 조인트가 {}개뿐이라 IK 곡선이 단순합니다 (주로 FK + 가슴 IK로 동작).',
        '背骨ジョイントが {} 個のみのため IK カーブは単純です (主に FK + 胸 IK で動作)。',
        '脊椎关节只有 {} 个，IK 曲线较简单（主要靠 FK + 胸部 IK）。'),
    '{} existing FK controls found → reused as the FK side': (
        '기존 FK 컨트롤러 {}개 발견 → FK 쪽으로 재사용',
        '既存の FK コントローラーを {} 個検出 → FK 側として再利用',
        '发现 {} 个现有 FK 控制器 → 作为 FK 端复用'),
    'The waist already has a control ({}) → reused as the Hips control': (
        '허리에 이미 컨트롤러가 있습니다 ({}) → Hips 컨트롤러로 재사용',
        '腰に既存のコントローラーがあります ({}) → Hips コントローラーとして再利用',
        '腰部已有控制器（{}）→ 复用为 Hips 控制器'),
    'The waist is already driven by ({}). Building the Hips control disconnects it.': (
        '허리를 이미 구동하는 노드가 있습니다 ({}). Hips 컨트롤러를 만들면 연결이 끊어집니다.',
        '腰はすでに ({}) で駆動されています。Hips コントローラーを作ると接続が切れます。',
        '腰部已被（{}）驱动。创建 Hips 控制器会断开它。'),
    'chest = by name ({})': (
        '가슴 = 이름으로 ({})',
        '胸 = 名前から ({})',
        '胸部 = 按名称（{}）'),
    'pelvis = by name ({})': (
        '골반 = 이름으로 ({})',
        '骨盤 = 名前から ({})',
        '骨盆 = 按名称（{}）'),
    'Only {}/{} existing FK controls → new ones are made with their shapes': (
        '기존 FK 컨트롤러가 {}/{}개뿐 → 그 모양으로 새로 만듭니다',
        '既存の FK コントローラーは {}/{} 個のみ → その形状で新しく作成します',
        '现有 FK 控制器只有 {}/{} 个 → 按其形状新建'),
    '{} is driven by ({}) → disconnected when building.': (
        '{} 은(는) ({})에 의해 구동됨 → 빌드 시 연결이 끊어집니다.',
        '{} は ({}) で駆動されています → ビルド時に切断されます。',
        '{} 被（{}）驱动 → 生成时会断开。'),
    'This spine already has a spine rig ({}).': (
        '이 척추에는 이미 척추 리그가 있습니다 ({}).',
        'この背骨にはすでに背骨リグがあります ({})。',
        '此脊椎已有脊椎绑定（{}）。'),
    'This spine already has a spine rig: {}': (
        '이 척추에는 이미 척추 리그가 있습니다: {}',
        'この背骨にはすでに背骨リグがあります: {}',
        '此脊椎已有脊椎绑定：{}'),
    'Settings': (
        '설정',
        '設定',
        '设置'),
    'Language': (
        '언어',
        '言語',
        '语言'),
    'Show help text on every page': (
        '모든 페이지에 도움말 표시',
        'すべてのページにヘルプを表示',
        '在每个页面显示帮助文字'),
    "Open 'Advanced' sections by default": (
        "'고급' 항목을 기본으로 펼치기",
        '「詳細設定」を最初から開く',
        '默认展开“高级”部分'),
    'Reopen the last page I used': (
        '마지막에 사용한 페이지 다시 열기',
        '最後に使ったページを開く',
        '重新打开上次使用的页面'),
    'General': (
        '일반',
        '一般',
        '常规'),
    'Reuse existing FK controls': (
        '기존 FK 컨트롤러 재사용',
        '既存の FK コントローラーを再利用',
        '复用现有 FK 控制器'),
    'If they cannot be reused, take over their shape and color': (
        '재사용할 수 없으면 모양과 색상을 이어받기',
        '再利用できない場合は形状と色を引き継ぐ',
        '无法复用时继承其形状和颜色'),
    'Disconnect old drivers (MMD D-bones, expressions)': (
        '기존 구동 노드 끊기 (MMD D-본, Expression)',
        '既存のドライバーを切断 (MMD D ボーン、Expression)',
        '断开旧的驱动（MMD D 骨骼、Expression）'),
    'Rig building': (
        '리그 생성',
        'リグ作成',
        '绑定生成'),
    'Left / right name parts, separated by commas. Used to color FK controls by side.': (
        '왼쪽 / 오른쪽 이름 조각 (쉼표로 구분). FK 컨트롤러를 좌우 색으로 칠할 때 사용합니다.',
        '左 / 右の名前の一部 (カンマ区切り)。FK コントローラーを左右で色分けするのに使います。',
        '左 / 右的名称片段（用逗号分隔）。用于按左右为 FK 控制器上色。'),
    'Left side': (
        '왼쪽',
        '左側',
        '左侧'),
    'Right side': (
        '오른쪽',
        '右側',
        '右侧'),
    'Group names used by the Organize page.': (
        '정리 페이지에서 사용하는 그룹 이름입니다.',
        '「整理」ページで使うグループ名です。',
        '“整理”页面使用的组名称。'),
    'Master group': (
        '마스터 그룹',
        'マスターグループ',
        '主组'),
    'Controls group': (
        '컨트롤러 그룹',
        'コントローラーグループ',
        '控制器组'),
    'Constraints group': (
        'Constraint 그룹',
        'コンストレイントグループ',
        '约束组'),
    'Naming': (
        '이름 규칙',
        '命名',
        '命名'),
    "Settings are saved in Maya's preferences and kept after restarting Maya.": (
        '설정은 Maya 환경설정에 저장되어 Maya를 다시 시작해도 유지됩니다.',
        '設定は Maya のプリファレンスに保存され、再起動後も保持されます。',
        '设置保存在 Maya 首选项中，重启 Maya 后仍保留。'),
    'Reset all settings': (
        '모든 설정 초기화',
        'すべての設定をリセット',
        '重置所有设置'),
    'About': (
        '정보',
        '情報',
        '关于'),
    'Save': (
        '저장',
        '保存',
        '保存'),
    'Cancel': (
        '취소',
        'キャンセル',
        '取消'),
    'Controls made on the FK Controls page become the FK side of the new rig. No duplicates.': (
        'FK 컨트롤러 페이지에서 만든 컨트롤러가 새 리그의 FK 쪽이 됩니다. 중복 없음.',
        '「FK コントローラー」ページで作ったコントローラーが新しいリグの FK 側になります。重複しません。',
        '在“FK 控制器”页面创建的控制器会成为新绑定的 FK 端，不会重复。'),
    'Old controls are replaced by new ones that keep their look.': (
        '기존 컨트롤러를 같은 모양의 새 컨트롤러로 교체합니다.',
        '既存のコントローラーを同じ見た目の新しいものに置き換えます。',
        '用外观相同的新控制器替换旧控制器。'),
    'Prevents old constraints or expressions from fighting the new rig. Recommended.': (
        '기존 constraint나 Expression이 새 리그와 충돌하지 않게 합니다. 권장.',
        '古いコンストレイントや Expression が新しいリグと競合しないようにします。推奨。',
        '防止旧的约束或 Expression 与新绑定冲突。推荐。'),
    'Start': (
        '시작',
        'スタート',
        '开始'),
    '1  Prepare': (
        '1  준비',
        '1  準備',
        '1  准备'),
    '2  Rig': (
        '2  리그',
        '2  リグ',
        '2  绑定'),
    '3  Finish': (
        '3  마무리',
        '3  仕上げ',
        '3  收尾'),
    'Quick Start': (
        '빠른 시작',
        'クイックスタート',
        '快速入门'),
    'New here? Follow the steps below from top to bottom.': (
        '처음이신가요? 아래 단계를 위에서부터 순서대로 따라 하세요.',
        'はじめての方は、下の手順を上から順に進めてください。',
        '第一次使用？请按从上到下的顺序完成下面的步骤。'),
    'Import Model': (
        '모델 가져오기',
        'モデル読み込み',
        '导入模型'),
    'Bring a PMX / PMD / FBX model into Maya and fix missing textures.': (
        'PMX / PMD / FBX 모델을 Maya로 가져오고 빠진 텍스처를 복구합니다.',
        'PMX / PMD / FBX モデルを Maya に読み込み、見つからないテクスチャを修復します。',
        '将 PMX / PMD / FBX 模型导入 Maya 并修复丢失的贴图。'),
    'Bone Names': (
        '본 이름',
        'ボーン名',
        '骨骼名称'),
    'Rename Japanese MMD bones to standard names so every tool can find them.': (
        '일본어 MMD 본 이름을 표준 이름으로 바꿔 모든 도구가 찾을 수 있게 합니다.',
        '日本語の MMD ボーン名を標準名に変更し、すべてのツールが認識できるようにします。',
        '将日文 MMD 骨骼名改为标准名称，让所有工具都能识别。'),
    'FK Controls': (
        'FK 컨트롤러',
        'FK コントローラー',
        'FK 控制器'),
    'Clean up joint axes, then put a control curve on every joint.': (
        '조인트 축을 정리한 뒤 모든 조인트에 컨트롤 커브를 붙입니다.',
        'ジョイント軸を整えてから、すべてのジョイントにコントロールカーブを付けます。',
        '先整理关节轴向，再给每个关节添加控制曲线。'),
    'Arms & Legs': (
        '팔 & 다리',
        '腕 & 脚',
        '手臂与腿'),
    'IK/FK switching arms and legs with foot roll.': (
        'IK/FK 전환이 되는 팔과 다리, 발 롤 포함.',
        'IK/FK 切り替えができる腕と脚 (フットロール付き)。',
        '可切换 IK/FK 的手臂和腿，带脚部滚动。'),
    'Spine': (
        '척추',
        '背骨',
        '脊椎'),
    'Waist-to-chest rig with Hips, Chest and Mid controls.': (
        '허리에서 가슴까지의 리그 (Hips, Chest, Mid 컨트롤러).',
        '腰から胸までのリグ (Hips · Chest · Mid コントローラー)。',
        '从腰部到胸部的绑定（Hips、Chest、Mid 控制器）。'),
    'Face': (
        '얼굴',
        '顔',
        '面部'),
    'Face board and blendshape (morph) sliders.': (
        '페이스 보드와 blendShape(모프) 슬라이더.',
        'フェイスボードと blendShape (モーフ) スライダー。',
        '面部面板与 blendShape（变形）滑块。'),
    'Auto Biped': (
        '자동 바이페드',
        'オートバイペッド',
        '自动两足'),
    'No skeleton yet? Build a complete rig from guide joints.': (
        '아직 스켈레톤이 없나요? 가이드 조인트로 전체 리그를 만듭니다.',
        'スケルトンがまだない場合、ガイドジョイントからリグ一式を作成します。',
        '还没有骨架？用引导关节生成完整绑定。'),
    'Mirror': (
        '미러',
        'ミラー',
        '镜像'),
    'Copy left-side controls to the right side.': (
        '왼쪽 컨트롤러를 오른쪽으로 복사합니다.',
        '左側のコントローラーを右側にコピーします。',
        '将左侧控制器复制到右侧。'),
    'Control Style': (
        '컨트롤러 스타일',
        'コントローラースタイル',
        '控制器样式'),
    'Color, line width and shape of control curves.': (
        '컨트롤 커브의 색상, 선 두께, 모양.',
        'コントロールカーブの色・線の太さ・形状。',
        '控制曲线的颜色、线宽和形状。'),
    'Organize': (
        '정리',
        '整理',
        '整理'),
    'Tidy the Outliner and lock or reset controls.': (
        '아웃라이너를 정리하고 컨트롤러를 잠그거나 초기화합니다.',
        'アウトライナーを整理し、コントローラーをロック / リセットします。',
        '整理大纲视图，并锁定或重置控制器。'),
    'Import the model': (
        '모델 가져오기',
        'モデルを読み込む',
        '导入模型'),
    'Drop a .pmx file on the Import page and press Import to Maya.': (
        "가져오기 페이지에 .pmx 파일을 놓고 'Maya로 가져오기'를 누르세요.",
        '「読み込み」ページに .pmx ファイルをドロップし、「Maya に読み込む」を押します。',
        '将 .pmx 文件拖到“导入”页，然后点击“导入到 Maya”。'),
    'Standardize bone names': (
        '본 이름 표준화',
        'ボーン名を標準化',
        '标准化骨骼名称'),
    'Press Auto-suggest names, check the table, then Apply.': (
        "'이름 자동 제안'을 누르고 표를 확인한 뒤 적용하세요.",
        '「名前を自動提案」を押し、表を確認してから「適用」します。',
        '点击“自动建议名称”，检查表格后点“应用”。'),
    'Create FK controls': (
        'FK 컨트롤러 만들기',
        'FK コントローラーを作成',
        '创建 FK 控制器'),
    'Select the root joint and press Create FK Controls.': (
        "루트 조인트를 선택하고 'FK 컨트롤러 만들기'를 누르세요.",
        'ルートジョイントを選択し、「FK コントローラーを作成」を押します。',
        '选择根关节，然后点击“创建 FK 控制器”。'),
    'Rig arms and legs': (
        '팔과 다리 리그',
        '腕と脚をリグ',
        '绑定手臂和腿'),
    'Click Left Leg, Build, and repeat for the other limbs.': (
        "'왼쪽 다리'를 누르고 빌드, 나머지 팔다리도 반복하세요.",
        '「左脚」を押してビルドし、他の手足も同様に繰り返します。',
        '点击“左腿”，生成，然后对其他肢体重复。'),
    'Rig the spine': (
        '척추 리그',
        '背骨をリグ',
        '绑定脊椎'),
    'Press Detect waist & spine, then Build.': (
        "'허리 & 척추 감지'를 누른 뒤 빌드하세요.",
        '「腰 & 背骨を検出」を押してからビルドします。',
        '点击“检测腰部与脊椎”，然后生成。'),
    'Add facial controls': (
        '얼굴 컨트롤러 추가',
        '顔のコントローラーを追加',
        '添加面部控制器'),
    "Build the face board from the model's morphs.": (
        '모델의 모프로 페이스 보드를 만듭니다.',
        'モデルのモーフからフェイスボードを作成します。',
        '根据模型的变形创建面部面板。'),
    'Group everything under one master group.': (
        '모든 것을 하나의 마스터 그룹 아래로 정리합니다.',
        'すべてを 1 つのマスターグループの下にまとめます。',
        '将所有内容归入一个主组。'),
    'Ready · the mouse wheel never changes values · one slider drag = one undo': (
        '준비됨 · 마우스 휠로 값이 바뀌지 않음 · 슬라이더 한 번 드래그 = 실행 취소 한 번',
        '準備完了 · マウスホイールで値は変わりません · スライダー 1 回のドラッグ = 取り消し 1 回',
        '就绪 · 鼠标滚轮不会改变数值 · 拖动一次滑块 = 一次撤销'),
    'This toolbox turns an MMD model into an animation-ready Maya rig. Do the steps in order; each one has its own page in the menu on the left. Hover over any button to see what it does.': (
        '이 툴박스는 MMD 모델을 애니메이션용 Maya 리그로 바꿔 줍니다. 단계를 순서대로 진행하세요. 각 단계는 왼쪽 메뉴에 자기 페이지가 있습니다. 버튼 위에 마우스를 올리면 설명이 나옵니다.',
        'このツールボックスは MMD モデルをアニメーション用の Maya リグに変換します。手順を順番に進めてください。各手順は左のメニューにページがあります。ボタンにマウスを乗せると説明が表示されます。',
        '本工具箱可将 MMD 模型变成可直接做动画的 Maya 绑定。请按顺序完成各步骤，每一步在左侧菜单都有对应页面。鼠标悬停在按钮上可查看说明。'),
    'Rig an MMD model': (
        'MMD 모델 리깅하기',
        'MMD モデルをリグする',
        '绑定 MMD 模型'),
    'Other ways to start': (
        '다른 시작 방법',
        'ほかの始め方',
        '其他开始方式'),
    'Tips': (
        '팁',
        'ヒント',
        '提示'),
    'Ctrl+Z undoes any build step, and one slider drag is a single undo.': (
        'Ctrl+Z로 모든 빌드 단계를 되돌릴 수 있고, 슬라이더 한 번 드래그는 실행 취소 한 번입니다.',
        'Ctrl+Z でどのビルド手順も元に戻せます。スライダーの 1 回のドラッグは取り消し 1 回です。',
        'Ctrl+Z 可撤销任何生成步骤，拖动一次滑块只算一次撤销。'),
    'Settings: change the language, hide help text, or turn safety options on and off.': (
        '설정: 언어 변경, 도움말 숨기기, 안전 옵션 켜고 끄기.',
        '設定: 言語の変更、ヘルプの非表示、安全オプションのオン / オフ。',
        '设置：更改语言、隐藏帮助文字、开关安全选项。'),
    'Options you rarely need are inside the Advanced boxes. Click a box title to open it.': (
        "자주 쓰지 않는 옵션은 '고급' 상자 안에 있습니다. 상자 제목을 누르면 열립니다.",
        'あまり使わないオプションは「詳細設定」ボックスの中にあります。タイトルをクリックすると開きます。',
        '不常用的选项在“高级”框内，点击框标题即可展开。'),
    'Errors are shown in the status line at the bottom of the window.': (
        '오류는 창 아래쪽 상태 표시줄에 나타납니다.',
        'エラーはウィンドウ下部のステータス行に表示されます。',
        '错误会显示在窗口底部的状态栏中。'),
    '1. Rename bones': (
        '1. 본 이름 바꾸기',
        '1. ボーン名の変更',
        '1. 重命名骨骼'),
    'Scan the scene, let the toolbox suggest names, check the table, then apply.': (
        '장면을 스캔하고 툴박스가 제안한 이름을 표에서 확인한 뒤 적용하세요.',
        'シーンをスキャンし、ツールボックスが提案した名前を表で確認してから適用します。',
        '扫描场景，让工具箱建议名称，检查表格后应用。'),
    'Bones not scanned yet': (
        '아직 본을 스캔하지 않음',
        'ボーンはまだスキャンされていません',
        '尚未扫描骨骼'),
    'Put bones in the NameMatcher: namespace': (
        '본을 NameMatcher: 네임스페이스에 넣기',
        'ボーンを NameMatcher: ネームスペースに入れる',
        '将骨骼放入 NameMatcher: 命名空间'),
    'Avoids name clashes with the Advanced Skeleton FitSkeleton.': (
        'Advanced Skeleton의 FitSkeleton과 이름이 겹치지 않게 합니다.',
        'Advanced Skeleton の FitSkeleton と名前が衝突しないようにします。',
        '避免与 Advanced Skeleton 的 FitSkeleton 重名。'),
    'Include secondary bones (hair, clothes)': (
        '보조 본 포함 (머리카락, 옷)',
        '補助ボーンを含める (髪、服)',
        '包含次要骨骼（头发、衣服）'),
    'Off = only the ~60 core bones are sent to AI, which keeps the answer accurate.': (
        '끄면 핵심 본 약 60개만 AI에 보내 답이 정확해집니다.',
        'オフ = 主要ボーン約 60 本のみを AI に送るので、回答が正確になります。',
        '关闭 = 只把约 60 根核心骨骼发给 AI，结果更准确。'),
    'Advanced: AI mapping (JSON) and rename options': (
        '고급: AI 매핑 (JSON)과 이름 변경 옵션',
        '詳細: AI マッピング (JSON) と名前変更オプション',
        '高级：AI 映射 (JSON) 与重命名选项'),
    'Paste the mapping JSON here, e.g. {"hidariude": "UpperArm_L"}': (
        '매핑 JSON을 여기에 붙여 넣으세요. 예: {"hidariude": "UpperArm_L"}',
        'マッピング JSON をここに貼り付けます。例: {"hidariude": "UpperArm_L"}',
        '在此粘贴映射 JSON，例如 {"hidariude": "UpperArm_L"}'),
    'Also update bone names inside expressions': (
        'Expression 안의 본 이름도 갱신',
        'Expression 内のボーン名も更新',
        '同时更新 Expression 中的骨骼名'),
    'Also rename matching *_ctrl controls': (
        '이름이 맞는 *_ctrl 컨트롤러도 이름 변경',
        '一致する *_ctrl コントローラーも名前変更',
        '同时重命名匹配的 *_ctrl 控制器'),
    '2. Clean up duplicate bones (optional)': (
        '2. 중복 본 정리 (선택)',
        '2. 重複ボーンの整理 (任意)',
        '2. 清理重复骨骼（可选）'),
    'Removes unskinned duplicate leg/IK bones and conflicting expressions. Bones with skin weights are always protected.': (
        '스킨 없는 중복 다리 / IK 본과 충돌하는 Expression을 지웁니다. 스킨 웨이트가 있는 본은 항상 보호됩니다.',
        'スキンなしの重複脚 / IK ボーンと競合する Expression を削除します。スキンウェイトのあるボーンは常に保護されます。',
        '删除未蒙皮的重复腿 / IK 骨骼和冲突的 Expression。带蒙皮权重的骨骼始终受保护。'),
    'Not diagnosed yet · skinned bones are protected': (
        '아직 진단 안 함 · 스킨된 본은 보호됨',
        '未診断 · スキン済みボーンは保護されます',
        '尚未诊断 · 已蒙皮骨骼受保护'),
    'Advanced: cleanup plan (JSON) and AI': (
        '고급: 정리 계획 (JSON)과 AI',
        '詳細: 整理プラン (JSON) と AI',
        '高级：清理计划 (JSON) 与 AI'),
    'Diagnose fills this in, or paste an AI answer here.': (
        "'진단'이 채워 주거나, 여기에 AI 답변을 붙여 넣으세요.",
        '「診断」で自動入力されます。または AI の回答をここに貼り付けます。',
        '“诊断”会自动填写，也可以把 AI 的回答粘贴到这里。'),
    '1. Joint orient': (
        '1. 조인트 방향',
        '1. ジョイントの向き',
        '1. 关节方向'),
    'Fix joint axes before making controls. Skin-safe mode keeps the bound mesh intact.': (
        '컨트롤러를 만들기 전에 조인트 축을 정리하세요. 스킨 안전 모드는 바인딩된 메시를 그대로 유지합니다.',
        'コントローラーを作る前にジョイント軸を整えます。スキンセーフモードはバインド済みメッシュを崩しません。',
        '创建控制器前先修正关节轴向。蒙皮安全模式会保持已绑定网格不变。'),
    'Include child joints': (
        '자식 조인트 포함',
        '子ジョイントを含める',
        '包含子关节'),
    'Skin-safe mode': (
        '스킨 안전 모드',
        'スキンセーフモード',
        '蒙皮安全模式'),
    'Updates bindPreMatrix so a skinned mesh does not deform.': (
        'bindPreMatrix를 갱신해 스킨된 메시가 변형되지 않게 합니다.',
        'bindPreMatrix を更新して、スキン済みメッシュが変形しないようにします。',
        '更新 bindPreMatrix，使已蒙皮网格不变形。'),
    'Advanced: fine-tune rotation': (
        '고급: 회전 미세 조정',
        '詳細: 回転の微調整',
        '高级：微调旋转'),
    '2. Create FK controls': (
        '2. FK 컨트롤러 만들기',
        '2. FK コントローラーを作成',
        '2. 创建 FK 控制器'),
    'Select the top joint (for example the root) and press Create. Controls are colored by side.': (
        "맨 위 조인트(예: 루트)를 선택하고 '만들기'를 누르세요. 컨트롤러는 좌우에 따라 색이 칠해집니다.",
        '最上位のジョイント (例: ルート) を選択して「作成」を押します。コントローラーは左右で色分けされます。',
        '选择最顶层关节（例如根关节）并点击“创建”。控制器会按左右上色。'),
    'Shape': (
        '모양',
        '形状',
        '形状'),
    'Size': (
        '크기',
        'サイズ',
        '大小'),
    'Line width': (
        '선 두께',
        '線の太さ',
        '线宽'),
    'Colors': (
        '색상',
        '色',
        '颜色'),
    'Follow parent joint': (
        '부모 조인트 따라가기',
        '親ジョイントに追従',
        '跟随父关节'),
    'Scale constraint': (
        '스케일 Constraint',
        'スケールコンストレイント',
        '缩放约束'),
    'Advanced: skip rules': (
        '고급: 건너뛰기 규칙',
        '詳細: スキップ規則',
        '高级：跳过规则'),
    'Skip joints that belong to an IK/FK rig': (
        'IK/FK 리그에 속한 조인트 건너뛰기',
        'IK/FK リグに属するジョイントをスキップ',
        '跳过属于 IK/FK 绑定的关节'),
    'Skip joints that already have a control': (
        '이미 컨트롤러가 있는 조인트 건너뛰기',
        'すでにコントローラーがあるジョイントをスキップ',
        '跳过已有控制器的关节'),
    'Squash & stretch for FK controls (head, chest, tail)': (
        'FK 컨트롤러 스쿼시 & 스트레치 (머리, 가슴, 꼬리)',
        'FK コントローラーのスカッシュ & ストレッチ (頭、胸、尻尾)',
        'FK 控制器挤压与拉伸（头、胸、尾巴）'),
    'Stretch axis': (
        '늘어나는 축',
        '伸縮軸',
        '拉伸轴'),
    '1. Build an arm or leg': (
        '1. 팔 또는 다리 만들기',
        '1. 腕または脚を作成',
        '1. 生成手臂或腿'),
    'Click a body part to detect its joints automatically, check the fields, then Build.': (
        '부위를 누르면 조인트가 자동으로 감지됩니다. 칸을 확인한 뒤 빌드하세요.',
        '部位をクリックするとジョイントが自動検出されます。欄を確認してからビルドします。',
        '点击身体部位即可自动检测关节，检查各栏后生成。'),
    'Name / type': (
        '이름 / 종류',
        '名前 / 種類',
        '名称 / 类型'),
    'Middle': (
        '중간',
        '中間',
        '中间'),
    'End': (
        '끝',
        '末端',
        '末端'),
    'Ball / toe': (
        '볼 / 발가락',
        'ボール / つま先',
        '脚掌 / 脚趾'),
    'What the IK hand/foot follows. Character root: moving the character carries the feet, rotating the pelvis does not drag them.': (
        'IK 손/발이 따라갈 대상. 캐릭터 루트: 캐릭터를 옮기면 발도 따라오고, 골반을 돌려도 발은 끌려가지 않습니다.',
        'IK の手 / 足が追従する対象。キャラクタールート: キャラクターを動かすと足も付いてきますが、骨盤を回しても足は引きずられません。',
        'IK 手 / 脚跟随的对象。角色根：移动角色时脚会跟随，旋转骨盆时脚不会被带动。'),
    'IK follows': (
        'IK가 따라갈 대상',
        'IK の追従先',
        'IK 跟随'),
    'Foot roll (legs)': (
        '발 롤 (다리)',
        'フットロール (脚)',
        '脚部滚动（腿）'),
    'Squash & stretch': (
        '스쿼시 & 스트레치',
        'スカッシュ & ストレッチ',
        '挤压与拉伸'),
    'IK auto stretch, soft IK, auto squash, length and volume controls.': (
        'IK 자동 늘림, 소프트 IK, 자동 스쿼시, 길이 및 부피 컨트롤.',
        'IK 自動ストレッチ、ソフト IK、自動スカッシュ、長さとボリュームの制御。',
        'IK 自动拉伸、柔性 IK、自动挤压、长度与体积控制。'),
    'Knee/elbow follows the foot/hand': (
        '무릎/팔꿈치가 발/손을 따라감',
        '膝 / 肘が足 / 手に追従',
        '膝 / 肘跟随脚 / 手'),
    'Adds a Follow attribute on the pole vector control (legs 1, arms 0).': (
        '폴 벡터 컨트롤러에 Follow 속성을 추가합니다 (다리 1, 팔 0).',
        'ポールベクターコントローラーに Follow アトリビュートを追加します (脚 1、腕 0)。',
        '在极向量控制器上添加 Follow 属性（腿 1，手臂 0）。'),
    'Advanced: more build tools': (
        '고급: 추가 빌드 도구',
        '詳細: その他のビルドツール',
        '高级：更多生成工具'),
    'Squash & stretch: auto stretch on by default': (
        '스쿼시 & 스트레치: 자동 늘림 기본 켜짐',
        'スカッシュ & ストレッチ: 自動ストレッチを既定でオン',
        '挤压与拉伸：默认开启自动拉伸'),
    '2. IK / FK switch': (
        '2. IK / FK 전환',
        '2. IK / FK 切り替え',
        '2. IK / FK 切换'),
    'Snap copies the current pose to the other mode before switching, so nothing jumps.': (
        '스냅은 전환 전에 현재 포즈를 다른 모드로 복사하므로 튀지 않습니다.',
        'スナップは切り替え前に現在のポーズをもう一方のモードにコピーするので、ポーズが飛びません。',
        '吸附会在切换前把当前姿势复制到另一模式，因此不会跳变。'),
    '3. Foot roll': (
        '3. 발 롤',
        '3. フットロール',
        '3. 脚部滚动'),
    'Each pivot (heel, toe tip, sides, ball, toes) also has its own control on the foot.': (
        '각 피벗(뒤꿈치, 발끝, 양옆, 볼, 발가락)마다 발 위에 전용 컨트롤러도 있습니다.',
        '各ピボット (かかと、つま先、左右、ボール、足指) には足の上に専用のコントローラーもあります。',
        '每个枢轴（脚跟、脚尖、两侧、脚掌、脚趾）在脚上也有各自的控制器。'),
    'Advanced: foot pivot controls': (
        '고급: 발 피벗 컨트롤러',
        '詳細: 足ピボットコントローラー',
        '高级：脚部枢轴控制器'),
    'Squash & stretch (rig selected in step 2)': (
        '스쿼시 & 스트레치 (2단계에서 선택한 리그)',
        'スカッシュ & ストレッチ (手順 2 で選んだリグ)',
        '挤压与拉伸（第 2 步选中的绑定）'),
    'Knee / elbow follow (rig selected in step 2)': (
        '무릎 / 팔꿈치 따라가기 (2단계에서 선택한 리그)',
        '膝 / 肘の追従 (手順 2 で選んだリグ)',
        '膝 / 肘跟随（第 2 步选中的绑定）'),
    '1. Detect and build': (
        '1. 감지하고 빌드',
        '1. 検出してビルド',
        '1. 检测并生成'),
    'Finds the chest and pelvis from the arms and legs, so it works with any bone names. IK = spline IK with a Chest control (move/rotate) and a Mid control (move).': (
        '팔과 다리로부터 가슴과 골반을 찾으므로 본 이름과 상관없이 동작합니다. IK = Chest 컨트롤러(이동/회전)와 Mid 컨트롤러(이동)가 있는 스플라인 IK.',
        '腕と脚から胸と骨盤を見つけるので、ボーン名に関係なく動作します。IK = Chest コントローラー (移動 / 回転) と Mid コントローラー (移動) 付きのスプライン IK。',
        '根据手臂和腿找到胸部与骨盆，因此与骨骼名称无关。IK = 带 Chest 控制器（移动 / 旋转）和 Mid 控制器（移动）的样条 IK。'),
    'Name / size': (
        '이름 / 크기',
        '名前 / サイズ',
        '名称 / 大小'),
    'Waist': (
        '허리',
        '腰',
        '腰部'),
    'Chest': (
        '가슴',
        '胸',
        '胸部'),
    'Neck': (
        '목',
        '首',
        '颈部'),
    'Detection results appear here.': (
        '감지 결과가 여기에 표시됩니다.',
        '検出結果がここに表示されます。',
        '检测结果将显示在这里。'),
    'Hips control': (
        'Hips 컨트롤러',
        'Hips コントローラー',
        'Hips 控制器'),
    'Reuses an existing control on the waist, or makes a new one.': (
        '허리에 있는 기존 컨트롤러를 재사용하거나 새로 만듭니다.',
        '腰にある既存のコントローラーを再利用するか、新しく作成します。',
        '复用腰部现有的控制器，或新建一个。'),
    'Start in IK mode': (
        'IK 모드로 시작',
        'IK モードで開始',
        '以 IK 模式开始'),
    'Chest also follows hips rotation': (
        '가슴이 Hips 회전도 따라감',
        '胸が Hips の回転にも追従',
        '胸部也跟随 Hips 旋转'),
    'Off (recommended): moving the hips carries the chest, rotating the hips leaves it in place. Change later with Chest_IK_ctrl.FollowHips.': (
        '끔(권장): Hips를 옮기면 가슴이 따라오고, Hips를 돌리면 가슴은 제자리에 있습니다. 나중에 Chest_IK_ctrl.FollowHips로 바꿀 수 있습니다.',
        'オフ (推奨): Hips を動かすと胸が付いてきて、Hips を回しても胸はその場に残ります。後から Chest_IK_ctrl.FollowHips で変更できます。',
        '关闭（推荐）：移动 Hips 时胸部跟随，旋转 Hips 时胸部保持不动。之后可用 Chest_IK_ctrl.FollowHips 更改。'),
    'Advanced: maintenance': (
        '고급: 유지 보수',
        '詳細: メンテナンス',
        '高级：维护'),
    '1. Guide skeleton': (
        '1. 가이드 스켈레톤',
        '1. ガイドスケルトン',
        '1. 引导骨架'),
    'Creates T-pose guide joints with standard names. Move only the left (_L) and center joints to fit the mesh; the right side is mirrored at build time. (Front = +Z, left = +X)': (
        '표준 이름의 T포즈 가이드 조인트를 만듭니다. 왼쪽(_L)과 중앙 조인트만 메시에 맞게 옮기세요. 오른쪽은 빌드할 때 미러됩니다. (정면 = +Z, 왼쪽 = +X)',
        '標準名の T ポーズガイドジョイントを作成します。左 (_L) と中央のジョイントだけをメッシュに合わせて動かしてください。右側はビルド時にミラーされます。(正面 = +Z、左 = +X)',
        '创建标准命名的 T 姿势引导关节。只需将左侧 (_L) 和中心关节移到网格上，右侧会在生成时镜像。（正面 = +Z，左 = +X）'),
    'Fingers': (
        '손가락',
        '指',
        '手指'),
    '2. Build the rig (one click)': (
        '2. 리그 만들기 (원클릭)',
        '2. リグを作成 (ワンクリック)',
        '2. 生成绑定（一键）'),
    'Main (move + global scale) › COG › Hips / Spine / Chest / Neck / Head · clavicles · IK/FK arms and legs with foot roll · finger FK': (
        'Main (이동 + 전체 스케일) › COG › Hips / Spine / Chest / Neck / Head · 쇄골 · 발 롤이 있는 IK/FK 팔다리 · 손가락 FK',
        'Main (移動 + 全体スケール) › COG › Hips / Spine / Chest / Neck / Head · 鎖骨 · フットロール付き IK/FK 手足 · 指 FK',
        'Main（移动 + 整体缩放）› COG › Hips / Spine / Chest / Neck / Head · 锁骨 · 带脚部滚动的 IK/FK 四肢 · 手指 FK'),
    'Control size': (
        '컨트롤러 크기',
        'コントローラーのサイズ',
        '控制器大小'),
    'Legs start in IK': (
        '다리를 IK로 시작',
        '脚を IK で開始',
        '腿以 IK 开始'),
    'Arms start in IK': (
        '팔을 IK로 시작',
        '腕を IK で開始',
        '手臂以 IK 开始'),
    'Finger controls': (
        '손가락 컨트롤러',
        '指コントローラー',
        '手指控制器'),
    'Advanced: build options': (
        '고급: 빌드 옵션',
        '詳細: ビルドオプション',
        '高级：生成选项'),
    'Mirror L → R before building': (
        '빌드 전에 L → R 미러',
        'ビルド前に L → R ミラー',
        '生成前镜像 L → R'),
    'Skipped automatically on a skinned skeleton.': (
        '스킨된 스켈레톤에서는 자동으로 건너뜁니다.',
        'スキン済みのスケルトンでは自動的にスキップされます。',
        '已蒙皮的骨架会自动跳过。'),
    'Re-orient joints before building': (
        '빌드 전에 조인트 방향 재설정',
        'ビルド前にジョイントの向きを再設定',
        '生成前重新设置关节方向'),
    '3. Manage': (
        '3. 관리',
        '3. 管理',
        '3. 管理'),
    '1. Left / right names': (
        '1. 왼쪽 / 오른쪽 이름',
        '1. 左 / 右の名前',
        '1. 左 / 右名称'),
    'Name parts that tell the left side from the right. Click a preset or type your own.': (
        '왼쪽과 오른쪽을 구분하는 이름 조각입니다. 프리셋을 누르거나 직접 입력하세요.',
        '左右を区別する名前の一部です。プリセットをクリックするか、直接入力します。',
        '用于区分左右的名称片段。点击预设或自行输入。'),
    'Swap source and target': (
        '원본과 대상 바꾸기',
        'ソースとターゲットを入れ替え',
        '交换源与目标'),
    'Advanced: mirror options': (
        '고급: 미러 옵션',
        '詳細: ミラーオプション',
        '高级：镜像选项'),
    'Name match': (
        '이름 일치',
        '名前の一致',
        '名称匹配'),
    'Behavior': (
        '동작 방식',
        '動作',
        '行为'),
    'Mirror plane': (
        '미러 평면',
        'ミラー平面',
        '镜像平面'),
    "New control follows the target's parent joint": (
        '새 컨트롤러가 대상의 부모 조인트를 따라감',
        '新しいコントローラーがターゲットの親ジョイントに追従',
        '新控制器跟随目标的父关节'),
    'Selected sources only': (
        '선택한 원본만',
        '選択したソースのみ',
        '仅限选中的源'),
    'Recolor mirrored controls': (
        '미러된 컨트롤러 색 다시 칠하기',
        'ミラーしたコントローラーの色を塗り直す',
        '为镜像后的控制器重新上色'),
    'Inspect includes children': (
        '검사 시 자식 포함',
        '検査に子を含める',
        '检查时包含子级'),
    '2. Check before mirroring': (
        '2. 미러 전에 확인',
        '2. ミラー前に確認',
        '2. 镜像前检查'),
    'Apply to': (
        '적용 대상',
        '適用先',
        '应用于'),
    'Selected': (
        '선택',
        '選択',
        '所选'),
    'Selected + children': (
        '선택 + 자식',
        '選択 + 子',
        '所选 + 子级'),
    'Whole scene': (
        '장면 전체',
        'シーン全体',
        '整个场景'),
    'Live preview': (
        '실시간 미리보기',
        'ライブプレビュー',
        '实时预览'),
    'Color': (
        '색상',
        '色',
        '颜色'),
    "Advanced: custom angle and 'Apply style' button": (
        "고급: 사용자 각도와 '스타일 적용' 버튼",
        '詳細: カスタム角度と「スタイルを適用」ボタン',
        '高级：自定义角度与“应用样式”按钮'),
    'Apply style sets color': (
        "'스타일 적용'이 색상 설정",
        '「スタイルを適用」で色を設定',
        '“应用样式”会设置颜色'),
    'Apply style sets line width': (
        "'스타일 적용'이 선 두께 설정",
        '「スタイルを適用」で線の太さを設定',
        '“应用样式”会设置线宽'),
    'Not scanned yet': (
        '아직 스캔 안 함',
        '未スキャン',
        '尚未扫描'),
    'Refresh': (
        '새로고침',
        '更新',
        '刷新'),
    '1. Face board': (
        '1. 페이스 보드',
        '1. フェイスボード',
        '1. 面部面板'),
    "A transparent head-shaped board with brow, eye and mouth controls sized to the character's head. Move the yellow knobs to animate.": (
        '눈썹, 눈, 입 컨트롤러가 있는 투명한 머리 모양 보드로, 캐릭터 머리 크기에 맞춰집니다. 노란 손잡이를 움직여 애니메이션하세요.',
        '眉・目・口のコントローラーが付いた透明な頭の形のボードで、キャラクターの頭のサイズに合わせて作られます。黄色いノブを動かしてアニメーションします。',
        '带眉毛、眼睛、嘴巴控制器的透明头形面板，按角色头部大小生成。移动黄色旋钮即可制作动画。'),
    'Placement': (
        '배치',
        '配置',
        '放置'),
    'Scale / sliders': (
        '스케일 / 슬라이더',
        'スケール / スライダー',
        '缩放 / 滑块'),
    'Advanced: board options and display': (
        '고급: 보드 옵션과 표시',
        '詳細: ボードオプションと表示',
        '高级：面板选项与显示'),
    'Drive morphs with the same name on other meshes': (
        '다른 메시의 같은 이름 모프도 구동',
        'ほかのメッシュの同名モーフも駆動',
        '同时驱动其他网格上的同名变形'),
    'Eyelashes, teeth or brows on separate meshes follow the same morph.': (
        '별도 메시에 있는 속눈썹, 이, 눈썹도 같은 모프를 따라갑니다.',
        '別メッシュのまつ毛・歯・眉も同じモーフに追従します。',
        '位于其他网格上的睫毛、牙齿、眉毛也会跟随同一变形。'),
    'Combine all blendshape nodes into one board': (
        '모든 blendShape 노드를 하나의 보드로 합치기',
        'すべての blendShape ノードを 1 つのボードにまとめる',
        '将所有 blendShape 节点合并到一个面板'),
    '2. Morph sliders': (
        '2. 모프 슬라이더',
        '2. モーフスライダー',
        '2. 变形滑块'),
    'Search morphs...': (
        '모프 검색...',
        'モーフを検索...',
        '搜索变形...'),
    'Outliner status': (
        '아웃라이너 상태',
        'アウトライナーの状態',
        '大纲视图状态'),
    'Scanned automatically when this page opens.': (
        '이 페이지를 열면 자동으로 스캔합니다.',
        'このページを開くと自動的にスキャンします。',
        '打开此页面时自动扫描。'),
    '1. Put all controls under one master group': (
        '1. 모든 컨트롤러를 하나의 마스터 그룹 아래로',
        '1. すべてのコントローラーを 1 つのマスターグループの下へ',
        '1. 将所有控制器放到一个主组下'),
    'Group names can be changed in Settings → Naming.': (
        '그룹 이름은 설정 → 이름 규칙에서 바꿀 수 있습니다.',
        'グループ名は「設定 → 命名」で変更できます。',
        '组名称可在“设置 → 命名”中更改。'),
    'Separate constraints': (
        'Constraint 분리',
        'コンストレイントを分ける',
        '单独存放约束'),
    'Hide constraint group': (
        'Constraint 그룹 숨기기',
        'コンストレイントグループを非表示',
        '隐藏约束组'),
    'Delete empty groups': (
        '빈 그룹 삭제',
        '空のグループを削除',
        '删除空组'),
    'Color the Outliner': (
        '아웃라이너 색 칠하기',
        'アウトライナーに色を付ける',
        '为大纲视图上色'),
    '2. Group selected controls': (
        '2. 선택한 컨트롤러 그룹으로 묶기',
        '2. 選択したコントローラーをグループ化',
        '2. 将选中控制器分组'),
    'Group name': (
        '그룹 이름',
        'グループ名',
        '组名称'),
    'Move with the _offset parent (channels stay 0)': (
        '_offset 부모와 함께 이동 (채널은 0 유지)',
        '_offset 親ごと移動 (チャンネルは 0 のまま)',
        '连同 _offset 父级一起移动（通道保持 0）'),
    'Put inside the master group': (
        '마스터 그룹 안에 넣기',
        'マスターグループ内に入れる',
        '放入主组内'),
    '3. Maintenance': (
        '3. 유지 보수',
        '3. メンテナンス',
        '3. 维护'),
    'Advanced: channel locks': (
        '고급: 채널 잠금',
        '詳細: チャンネルのロック',
        '高级：通道锁定'),
    'Pick': (
        '지정',
        '指定',
        '拾取'),
    'Use the joint selected in the viewport': (
        '뷰포트에서 선택한 조인트 사용',
        'ビューポートで選択したジョイントを使う',
        '使用视口中选中的关节'),
    'Select color': (
        '색 선택',
        '色を選択',
        '选择颜色'),
    'Standard': (
        '표준',
        '標準',
        '标准'),
    'all': (
        '전체',
        'すべて',
        '全部'),
    'core': (
        '핵심',
        '主要',
        '核心'),
    'S&S on': (
        'S&S 켜짐',
        'S&S オン',
        'S&S 开'),
    'S&S off': (
        'S&S 꺼짐',
        'S&S オフ',
        'S&S 关'),
    'Hips reused': (
        'Hips 재사용',
        'Hips 再利用',
        '复用 Hips'),
    'Spine: FK controls matched to the IK pose (FK mode)': (
        '척추: FK 컨트롤러를 IK 포즈에 맞춤 (FK 모드)',
        '背骨: FK コントローラーを IK ポーズに合わせました (FK モード)',
        '脊椎：FK 控制器已匹配 IK 姿势（FK 模式）'),
    'Spine: IK controls matched to the FK pose (IK mode)': (
        '척추: IK 컨트롤러를 FK 포즈에 맞춤 (IK 모드)',
        '背骨: IK コントローラーを FK ポーズに合わせました (IK モード)',
        '脊椎：IK 控制器已匹配 FK 姿势（IK 模式）'),
    'Snapped FK → IK and switched to FK': (
        'FK → IK 스냅 후 FK로 전환',
        'FK → IK にスナップして FK に切り替えました',
        '已吸附 FK → IK 并切换到 FK'),
    'Snapped IK → FK and switched to IK': (
        'IK → FK 스냅 후 IK로 전환',
        'IK → FK にスナップして IK に切り替えました',
        '已吸附 IK → FK 并切换到 IK'),
    'Reset Foot Roll attributes': (
        '발 롤 속성 초기화됨',
        'フットロールのアトリビュートをリセットしました',
        '已重置脚部滚动属性'),
    'Mirrored left guides to the right side': (
        '왼쪽 가이드를 오른쪽으로 미러함',
        '左のガイドを右側にミラーしました',
        '已将左侧引导镜像到右侧'),
    'No blendshapes or facial joints found.': (
        'blendShape나 얼굴 조인트를 찾지 못했습니다.',
        'blendShape や顔のジョイントが見つかりません。',
        '未找到 blendShape 或面部关节。'),
    'Mixer synced from scene': (
        '장면에서 믹서를 동기화함',
        'シーンからミキサーを同期しました',
        '已从场景同步混合器'),
    'Face Board View opened': (
        '페이스 보드 뷰 열림',
        'フェイスボードビューを開きました',
        '已打开面部面板视图'),
    'Step-by-step guide for new users': (
        '처음 쓰는 사람을 위한 단계별 안내',
        'はじめての方向けのステップガイド',
        '新用户分步指南'),
    'Language, help text, safety options and naming': (
        '언어, 도움말, 안전 옵션, 이름 규칙',
        '言語・ヘルプ・安全オプション・命名',
        '语言、帮助文字、安全选项与命名'),
    'Settings saved': (
        '설정 저장됨',
        '設定を保存しました',
        '设置已保存'),
    'Naming standard': (
        '이름 규칙',
        '命名規則',
        '命名标准'),
    'Current name': (
        '현재 이름',
        '現在の名前',
        '当前名称'),
    'Original (.namae)': (
        '원래 이름 (.namae)',
        '元の名前 (.namae)',
        '原始名称 (.namae)'),
    'New name (editable)': (
        '새 이름 (수정 가능)',
        '新しい名前 (編集可)',
        '新名称（可编辑）'),
    'Skin': (
        '스킨',
        'スキン',
        '蒙皮'),
    'Copy a prompt for an AI chat, paste its JSON answer below, then load it into the table.': (
        'AI 채팅용 프롬프트를 복사하고, JSON 답변을 아래에 붙여 넣은 뒤 표로 불러오세요.',
        'AI チャット用のプロンプトをコピーし、JSON の回答を下に貼り付けてから表に読み込みます。',
        '复制给 AI 聊天的提示词，把 JSON 回答粘贴到下方，再载入表格。'),
    'Method': (
        '방식',
        '方式',
        '方式'),
    'Copy AI cleanup prompt': (
        'AI 정리 프롬프트 복사',
        'AI 整理プロンプトをコピー',
        '复制 AI 清理提示词'),
    'Copies bones, skin weights and expressions with a safe-cleanup prompt.': (
        '본, 스킨 웨이트, Expression을 안전 정리 프롬프트와 함께 복사합니다.',
        'ボーン・スキンウェイト・Expression を安全な整理用プロンプトと一緒にコピーします。',
        '将骨骼、蒙皮权重和 Expression 连同安全清理提示词一起复制。'),
    'Check plan': (
        '계획 확인',
        'プランを確認',
        '检查计划'),
    'Orient joints': (
        '조인트 방향 정리',
        'ジョイントの向きを設定',
        '设置关节方向'),
    'Angle': (
        '각도',
        '角度',
        '角度'),
    'Facing': (
        '방향',
        '向き',
        '朝向'),
    'Left': (
        '왼쪽',
        '左',
        '左'),
    'Center': (
        '중앙',
        '中央',
        '中'),
    'Right': (
        '오른쪽',
        '右',
        '右'),
    'Left / right name rules are in Settings → Naming.': (
        '왼쪽 / 오른쪽 이름 규칙은 설정 → 이름 규칙에 있습니다.',
        '左 / 右の名前ルールは「設定 → 命名」にあります。',
        '左 / 右命名规则在“设置 → 命名”中。'),
    'Adds SquashStretch (1 = normal, >1 stretch, <1 squash) and VolumeKeep to the selected controls. For arms and legs use the Arms & Legs page.': (
        "선택한 컨트롤러에 SquashStretch (1 = 보통, >1 늘림, <1 눌림)와 VolumeKeep을 추가합니다. 팔다리는 '팔 & 다리' 페이지를 쓰세요.",
        '選択したコントローラーに SquashStretch (1 = 通常、>1 伸び、<1 縮み) と VolumeKeep を追加します。腕と脚は「腕 & 脚」ページを使ってください。',
        '为选中的控制器添加 SquashStretch（1 = 正常，>1 拉伸，<1 挤压）和 VolumeKeep。手臂和腿请使用“手臂与腿”页面。'),
    'Volume keep': (
        '부피 유지',
        'ボリューム維持',
        '保持体积'),
    'Thigh / upper arm': (
        '허벅지 / 위팔',
        '太もも / 上腕',
        '大腿 / 上臂'),
    'Knee / elbow': (
        '무릎 / 팔꿈치',
        '膝 / 肘',
        '膝 / 肘'),
    'Ankle / wrist': (
        '발목 / 손목',
        '足首 / 手首',
        '脚踝 / 手腕'),
    'Legs only': (
        '다리 전용',
        '脚のみ',
        '仅限腿'),
    'Build IK/FK rig': (
        'IK/FK 리그 만들기',
        'IK/FK リグを作成',
        '生成 IK/FK 绑定'),
    'Reuse / take over existing FK controls and disconnect old drivers: Settings → Rig building.': (
        '기존 FK 컨트롤러 재사용 / 이어받기와 기존 구동 노드 끊기: 설정 → 리그 생성.',
        '既存 FK コントローラーの再利用 / 引き継ぎと古いドライバーの切断: 「設定 → リグ作成」。',
        '复用 / 继承现有 FK 控制器及断开旧驱动：“设置 → 绑定生成”。'),
    'FK 0 ↔ 1 IK': (
        'FK 0 ↔ 1 IK',
        'FK 0 ↔ 1 IK',
        'FK 0 ↔ 1 IK'),
    'To move a pivot, move its *_offset group.': (
        '피벗을 옮기려면 해당 *_offset 그룹을 움직이세요.',
        'ピボットを動かすには、その *_offset グループを動かします。',
        '要移动枢轴，请移动它的 *_offset 组。'),
    "'Add / upgrade' keeps current values. IK: AutoStretch, StretchMax, Softness, AutoSquash, Upper/LowerLength, Slide · PV: Pin · Switch: VolumeKeep": (
        "'추가 / 업그레이드'는 현재 값을 유지합니다. IK: AutoStretch, StretchMax, Softness, AutoSquash, Upper/LowerLength, Slide · PV: Pin · Switch: VolumeKeep",
        '「追加 / アップグレード」は現在の値を保持します。IK: AutoStretch, StretchMax, Softness, AutoSquash, Upper/LowerLength, Slide · PV: Pin · Switch: VolumeKeep',
        '“添加 / 升级”会保留当前数值。IK：AutoStretch, StretchMax, Softness, AutoSquash, Upper/LowerLength, Slide · PV：Pin · Switch：VolumeKeep'),
    'Follow 1 = the knee keeps pointing where the foot points. 0 = it stays in IK space. Can be keyed.': (
        'Follow 1 = 무릎이 발이 향하는 방향을 계속 가리킵니다. 0 = IK 공간에 머뭅니다. 키를 줄 수 있습니다.',
        'Follow 1 = 膝が足の向きを指し続けます。0 = IK スペースに留まります。キー設定可能。',
        'Follow 1 = 膝盖始终指向脚的朝向。0 = 停留在 IK 空间。可设关键帧。'),
    'Follow': (
        'Follow',
        'Follow',
        'Follow'),
    'Detect waist & spine': (
        '허리 & 척추 감지',
        '腰 & 背骨を検出',
        '检测腰部与脊椎'),
    'Joint above the spine (腰 / Hips)': (
        '척추 위쪽 시작 조인트 (腰 / Hips)',
        '背骨の上の起点ジョイント (腰 / Hips)',
        '脊椎起点关节（腰 / Hips）'),
    'Last spine joint (上半身2 / Chest)': (
        '마지막 척추 조인트 (上半身2 / Chest)',
        '最後の背骨ジョイント (上半身2 / Chest)',
        '最后一个脊椎关节（上半身2 / Chest）'),
    'Optional, sets the end point': (
        '선택 사항, 끝점을 정합니다',
        '任意、終点を決めます',
        '可选，用于确定终点'),
    'Build spine rig': (
        '척추 리그 만들기',
        '背骨リグを作成',
        '生成脊椎绑定'),
    'Upgrade older spine rigs (chest follows hips movement)': (
        '이전 척추 리그 업그레이드 (가슴이 Hips 이동을 따라감)',
        '古い背骨リグをアップグレード (胸が Hips の移動に追従)',
        '升级旧版脊椎绑定（胸部跟随 Hips 移动）'),
    'Spine rigs made with v3.10.0 left the chest behind when the hips moved. Fixes them in place.': (
        'v3.10.0으로 만든 척추 리그는 Hips를 옮기면 가슴이 뒤처졌습니다. 그 자리에서 고쳐 줍니다.',
        'v3.10.0 で作った背骨リグは Hips を動かすと胸が取り残されていました。その場で修正します。',
        '用 v3.10.0 生成的脊椎绑定在移动 Hips 时胸部会落后，此处可原地修复。'),
    'Height': (
        '키',
        '身長',
        '身高'),
    'Create guides': (
        '가이드 만들기',
        'ガイドを作成',
        '创建引导'),
    'Build biped rig': (
        '바이페드 리그 만들기',
        'バイペッドリグを作成',
        '生成两足绑定'),
    'From': (
        '원본',
        '元',
        '源'),
    'To': (
        '대상',
        '先',
        '目标'),
    'Create mirrored controls': (
        '미러 컨트롤러 만들기',
        'ミラーコントローラーを作成',
        '创建镜像控制器'),
    'Mirror shape only (existing controls)': (
        '모양만 미러 (기존 컨트롤러)',
        '形状のみミラー (既存のコントローラー)',
        '仅镜像形状（现有控制器）'),
    'Custom': (
        '사용자 지정',
        'カスタム',
        '自定义'),
    'Rotate': (
        '회전',
        '回転',
        '旋转'),
    'Replace with': (
        '교체할 모양',
        '置き換える形状',
        '替换为'),
    'Custom angle': (
        '사용자 각도',
        'カスタム角度',
        '自定义角度'),
    'Apply style': (
        '스타일 적용',
        'スタイルを適用',
        '应用样式'),
    'Applies the color and line width above in one step (when live preview is off).': (
        '위의 색상과 선 두께를 한 번에 적용합니다 (실시간 미리보기가 꺼져 있을 때).',
        '上の色と線の太さを一度に適用します (ライブプレビューがオフのとき)。',
        '一次性应用上方的颜色和线宽（实时预览关闭时）。'),
    'Build / rebuild face board': (
        '페이스 보드 만들기 / 다시 만들기',
        'フェイスボードを作成 / 再作成',
        '生成 / 重建面部面板'),
    'Scan again': (
        '다시 스캔',
        '再スキャン',
        '重新扫描'),
    'Organize all': (
        '전체 정리',
        'すべて整理',
        '全部整理'),
    'Group selected controls': (
        '선택한 컨트롤러 그룹으로 묶기',
        '選択したコントローラーをグループ化',
        '将选中控制器分组'),
    'Select a joint in Maya first.': (
        '먼저 Maya에서 조인트를 선택하세요.',
        '先に Maya でジョイントを選択してください。',
        '请先在 Maya 中选择一个关节。'),
    'Select a row in the bone table first.': (
        '먼저 본 표에서 행을 선택하세요.',
        '先にボーン表で行を選択してください。',
        '请先在骨骼表中选择一行。'),
    'Press Auto-suggest names or load an AI JSON first.': (
        "먼저 '이름 자동 제안'을 누르거나 AI JSON을 불러오세요.",
        '先に「名前を自動提案」を押すか、AI の JSON を読み込んでください。',
        '请先点击“自动建议名称”或载入 AI JSON。'),
    'To delete: {} bones · {} expressions · reset rotation {} · move weights {} · re-parent children {}': (
        '삭제 예정: 본 {}개 · Expression {}개 · 회전 초기화 {} · 웨이트 이관 {} · 자식 재부모 {}',
        '削除予定: ボーン {} · Expression {} · 回転リセット {} · ウェイト移動 {} · 子の親変更 {}',
        '将删除：骨骼 {} 个 · Expression {} 个 · 重置旋转 {} · 转移权重 {} · 重设子级父级 {}'),
    'Cleanup done: {} bones deleted · {} expressions deleted · {} rotations reset · {} weight moves · {} children kept{}': (
        '정리 완료: 본 {}개 삭제 · Expression {}개 삭제 · 회전 {}개 초기화 · 웨이트 이관 {}회 · 자식 {}개 유지{}',
        '整理完了: ボーン {} 削除 · Expression {} 削除 · 回転 {} リセット · ウェイト移動 {} · 子 {} 維持{}',
        '清理完成：删除骨骼 {} 个 · 删除 Expression {} 个 · 重置旋转 {} 个 · 转移权重 {} 次 · 保留子级 {} 个{}'),
    'new FK controls': (
        '새 FK 컨트롤러',
        '新しい FK コントローラー',
        '新 FK 控制器'),
    'Nothing detected': (
        '감지된 것 없음',
        '検出なし',
        '未检测到'),
    'Spine not detected · pick Waist and Chest yourself': (
        '척추를 감지하지 못함 · 허리와 가슴을 직접 지정하세요',
        '背骨を検出できません · 腰と胸を手動で指定してください',
        '未检测到脊椎 · 请手动指定腰部和胸部'),
    'Hips created': (
        'Hips 생성됨',
        'Hips を作成',
        '已创建 Hips'),
    'no Hips': (
        'Hips 없음',
        'Hips なし',
        '无 Hips'),
    'No spine rig (build one or press Refresh).': (
        '척추 리그가 없습니다 (만들거나 새로고침을 누르세요).',
        '背骨リグがありません (作成するか「更新」を押してください)。',
        '没有脊椎绑定（请先生成或点击“刷新”）。'),
    'No FK/IK switch selected (build a limb rig or press Refresh).': (
        '선택된 FK/IK 스위치가 없습니다 (팔다리 리그를 만들거나 새로고침을 누르세요).',
        'FK/IK スイッチが選択されていません (手足リグを作成するか「更新」を押してください)。',
        '未选择 FK/IK 开关（请生成肢体绑定或点击“刷新”）。'),
    'No FootRoll controller found.': (
        'FootRoll 컨트롤러를 찾지 못했습니다.',
        'FootRoll コントローラーが見つかりません。',
        '未找到 FootRoll 控制器。'),
    'Follow added': (
        'Follow 추가됨',
        'Follow を追加しました',
        '已添加 Follow'),
    'This limb already has Follow': (
        '이 팔다리에는 이미 Follow가 있습니다',
        'この手足にはすでに Follow があります',
        '此肢体已有 Follow'),
    'Follow removed': (
        'Follow 제거됨',
        'Follow を削除しました',
        '已移除 Follow'),
    'This limb has no Follow': (
        '이 팔다리에는 Follow가 없습니다',
        'この手足には Follow がありません',
        '此肢体没有 Follow'),
    'This foot has no pivot controls (built before v3.9). Rebuild the limb to get them.': (
        '이 발에는 피벗 컨트롤러가 없습니다 (v3.9 이전에 만듦). 팔다리를 다시 만들면 생깁니다.',
        'この足にはピボットコントローラーがありません (v3.9 より前に作成)。手足を再ビルドすると追加されます。',
        '此脚没有枢轴控制器（v3.9 之前生成）。重新生成该肢体即可获得。'),
    'Foot pivot controls shown': (
        '발 피벗 컨트롤러 표시',
        '足ピボットコントローラーを表示',
        '已显示脚部枢轴控制器'),
    'Foot pivot controls hidden': (
        '발 피벗 컨트롤러 숨김',
        '足ピボットコントローラーを非表示',
        '已隐藏脚部枢轴控制器'),
    'No biped rig in the scene.': (
        '장면에 바이페드 리그가 없습니다.',
        'シーンにバイペッドリグがありません。',
        '场景中没有两足绑定。'),
    'Enter both source and target tokens.': (
        '원본과 대상 이름 조각을 모두 입력하세요.',
        'ソースとターゲットの両方の名前の一部を入力してください。',
        '请同时输入源和目标名称片段。'),
    'The facial layer does not exist yet': (
        '얼굴 레이어가 아직 없습니다',
        '顔レイヤーはまだありません',
        '面部图层尚不存在'),
    'Open': (
        '열기',
        '開く',
        '打开'),
    'No skeleton yet? Build a full rig from guide joints.': (
        '아직 스켈레톤이 없나요? 가이드 조인트로 전체 리그를 만드세요.',
        'スケルトンがまだない場合は、ガイドジョイントからリグ一式を作成します。',
        '还没有骨架？用引导关节生成完整绑定。'),
    'Standard Maya English (for this toolbox)': (
        '표준 Maya 영어 (이 툴박스용)',
        '標準の Maya 英語名 (このツールボックス用)',
        '标准 Maya 英文（用于本工具箱）'),
    'Advanced Skeleton (biped · NameMatcher)': (
        'Advanced Skeleton (바이페드 · NameMatcher)',
        'Advanced Skeleton (バイペッド · NameMatcher)',
        'Advanced Skeleton（两足 · NameMatcher）'),
    'Scan bones': (
        '본 스캔',
        'ボーンをスキャン',
        '扫描骨骼'),
    'Auto-suggest names': (
        '이름 자동 제안',
        '名前を自動提案',
        '自动建议名称'),
    'Suggests a name for every bone using the naming standard above.': (
        '위의 이름 규칙에 따라 모든 본의 이름을 제안합니다.',
        '上の命名規則に従って、すべてのボーンの名前を提案します。',
        '按上方的命名标准为每根骨骼建议名称。'),
    'Apply new names': (
        '새 이름 적용',
        '新しい名前を適用',
        '应用新名称'),
    'Restore original names': (
        '원래 이름 복원',
        '元の名前に戻す',
        '恢复原始名称'),
    'Delete unskinned duplicate bones + conflicting expressions (recommended)': (
        '스킨 없는 중복 본 + 충돌 Expression 삭제 (권장)',
        'スキンなしの重複ボーン + 競合 Expression を削除 (推奨)',
        '删除未蒙皮的重复骨骼 + 冲突 Expression（推荐）'),
    'Delete conflicting expressions only + reset rotation (repairs twisted arms)': (
        '충돌 Expression만 삭제 + 회전 초기화 (꼬인 팔 복구)',
        '競合 Expression のみ削除 + 回転リセット (ねじれた腕を修復)',
        '仅删除冲突 Expression + 重置旋转（修复扭曲的手臂）'),
    'Move D-bone weights to normal bones, then delete D-bones': (
        'D-본 웨이트를 일반 본으로 옮긴 뒤 D-본 삭제',
        'D ボーンのウェイトを通常ボーンに移してから D ボーンを削除',
        '将 D 骨骼权重转移到普通骨骼后删除 D 骨骼'),
    'Diagnose': (
        '진단',
        '診断',
        '诊断'),
    'Finds unskinned duplicate bones and conflicting expressions.': (
        '스킨 없는 중복 본과 충돌하는 Expression을 찾습니다.',
        'スキンなしの重複ボーンと競合する Expression を探します。',
        '查找未蒙皮的重复骨骼和冲突的 Expression。'),
    'Run safe cleanup': (
        '안전 정리 실행',
        '安全な整理を実行',
        '执行安全清理'),
    'Ctrl+Z can undo it.': (
        'Ctrl+Z로 되돌릴 수 있습니다.',
        'Ctrl+Z で元に戻せます。',
        '可用 Ctrl+Z 撤销。'),
    'Aim axis': (
        '조준 축',
        'エイム軸',
        '瞄准轴'),
    'Up axis': (
        '업 축',
        'アップ軸',
        '向上轴'),
    'World up': (
        '월드 업',
        'ワールドアップ',
        '世界向上'),
    'Rotate −': (
        '회전 −',
        '回転 −',
        '旋转 −'),
    'Rotate +': (
        '회전 +',
        '回転 +',
        '旋转 +'),
    'Auto (bone direction)': (
        '자동 (본 방향)',
        '自動 (ボーンの向き)',
        '自动（骨骼方向）'),
    'Add squash & stretch': (
        '스쿼시 & 스트레치 추가',
        'スカッシュ & ストレッチを追加',
        '添加挤压与拉伸'),
    'Remove': (
        '제거',
        '削除',
        '移除'),
    'Leg': (
        '다리',
        '脚',
        '腿'),
    'Arm': (
        '팔',
        '腕',
        '手臂'),
    'Character root (recommended)': (
        '캐릭터 루트 (권장)',
        'キャラクタールート (推奨)',
        '角色根（推荐）'),
    'Limb parent (follows the pelvis)': (
        '팔다리 부모 (골반을 따라감)',
        '手足の親 (骨盤に追従)',
        '肢体父级（跟随骨盆）'),
    'World (fixed)': (
        '월드 (고정)',
        'ワールド (固定)',
        '世界（固定）'),
    'Foot roll only': (
        '발 롤만',
        'フットロールのみ',
        '仅脚部滚动'),
    'Adds a reverse foot to the End/Ball joints without an IK/FK rig.': (
        'IK/FK 리그 없이 End/Ball 조인트에 리버스 풋만 추가합니다.',
        'IK/FK リグなしで End/Ball ジョイントにリバースフットのみ追加します。',
        '不生成 IK/FK 绑定，仅为 End/Ball 关节添加反向脚。'),
    "Apply 'IK follows' to all rigs": (
        "'IK가 따라갈 대상'을 모든 리그에 적용",
        '「IK の追従先」をすべてのリグに適用',
        '将“IK 跟随”应用到所有绑定'),
    'Switches every existing limb rig to the IK space chosen above. Poses are kept.': (
        '기존의 모든 팔다리 리그를 위에서 고른 IK 공간으로 바꿉니다. 포즈는 유지됩니다.',
        '既存のすべての手足リグを上で選んだ IK スペースに切り替えます。ポーズは保持されます。',
        '将所有现有肢体绑定切换到上方选择的 IK 空间，姿势保持不变。'),
    'Select': (
        '선택',
        '選択',
        '选择'),
    'Switch to FK (keep pose)': (
        'FK로 전환 (포즈 유지)',
        'FK に切り替え (ポーズ維持)',
        '切换到 FK（保持姿势）'),
    'Switch to IK (keep pose)': (
        'IK로 전환 (포즈 유지)',
        'IK に切り替え (ポーズ維持)',
        '切换到 IK（保持姿势）'),
    'Reset': (
        '초기화',
        'リセット',
        '重置'),
    'Add / upgrade': (
        '추가 / 업그레이드',
        '追加 / アップグレード',
        '添加 / 升级'),
    'All rigs': (
        '모든 리그',
        'すべてのリグ',
        '所有绑定'),
    'Add': (
        '추가',
        '追加',
        '添加'),
    'Mirror L → R': (
        'L → R 미러',
        'L → R ミラー',
        '镜像 L → R'),
    'Deletes the right guides and mirrors the left ones.': (
        '오른쪽 가이드를 지우고 왼쪽 가이드를 미러합니다.',
        '右のガイドを削除して、左のガイドをミラーします。',
        '删除右侧引导并镜像左侧引导。'),
    'Re-orient': (
        '방향 재설정',
        '向きを再設定',
        '重新定向'),
    'Re-aims joint axes along the bones.': (
        '본을 따라 조인트 축을 다시 맞춥니다.',
        'ボーンに沿ってジョイント軸を合わせ直します。',
        '沿骨骼重新对齐关节轴向。'),
    'Select Main control': (
        'Main 컨트롤러 선택',
        'Main コントローラーを選択',
        '选择 Main 控制器'),
    'Remove biped rig': (
        '바이페드 리그 제거',
        'バイペッドリグを削除',
        '移除两足绑定'),
    'Auto (prefix / suffix / token)': (
        '자동 (접두사 / 접미사 / 토큰)',
        '自動 (接頭辞 / 接尾辞 / トークン)',
        '自动（前缀 / 后缀 / 片段）'),
    'Prefix only': (
        '접두사만',
        '接頭辞のみ',
        '仅前缀'),
    'World mirror (true CV mirror, matches target joint)': (
        '월드 미러 (실제 CV 미러, 대상 조인트에 맞춤)',
        'ワールドミラー (実際の CV ミラー、ターゲットジョイントに一致)',
        '世界镜像（真实 CV 镜像，匹配目标关节）'),
    'Behavior mirror (symmetric rotation)': (
        '동작 미러 (대칭 회전)',
        'ビヘイビアミラー (対称回転)',
        '行为镜像（对称旋转）'),
    'Plain copy (keeps local shape)': (
        '단순 복사 (로컬 모양 유지)',
        '単純コピー (ローカル形状を維持)',
        '直接复制（保持局部形状）'),
    'YZ plane (X → -X, default)': (
        'YZ 평면 (X → -X, 기본)',
        'YZ 平面 (X → -X、既定)',
        'YZ 平面（X → -X，默认）'),
    'XZ plane (Y → -Y)': (
        'XZ 평면 (Y → -Y)',
        'XZ 平面 (Y → -Y)',
        'XZ 平面（Y → -Y）'),
    'XY plane (Z → -Z)': (
        'XY 평면 (Z → -Z)',
        'XY 平面 (Z → -Z)',
        'XY 平面（Z → -Z）'),
    'Inspect selected joints': (
        '선택한 조인트 검사',
        '選択したジョイントを検査',
        '检查选中的关节'),
    'Scan all rigs': (
        '모든 리그 스캔',
        'すべてのリグをスキャン',
        '扫描所有绑定'),
    'Color by side (L / C / R)': (
        '좌우별 색 (L / C / R)',
        '左右で色分け (L / C / R)',
        '按左右上色（L / C / R）'),
    'Edit CVs': (
        'CV 편집',
        'CV を編集',
        '编辑 CV'),
    'Back to object mode': (
        '오브젝트 모드로 돌아가기',
        'オブジェクトモードに戻る',
        '返回对象模式'),
    'Replace': (
        '교체',
        '置き換え',
        '替换'),
    'Right of the head': (
        '머리 오른쪽',
        '頭の右',
        '头部右侧'),
    'Left of the head': (
        '머리 왼쪽',
        '頭の左',
        '头部左侧'),
    'Above the head': (
        '머리 위',
        '頭の上',
        '头部上方'),
    'Select facial groups': (
        '얼굴 그룹 선택',
        '顔グループを選択',
        '选择面部组'),
    'Show / hide facial layer': (
        '얼굴 레이어 보이기 / 숨기기',
        '顔レイヤーの表示 / 非表示',
        '显示 / 隐藏面部图层'),
    'All': (
        '전체',
        'すべて',
        '全部'),
    'Eyes': (
        '눈',
        '目',
        '眼睛'),
    'Brows': (
        '눈썹',
        '眉',
        '眉毛'),
    'Mouth': (
        '입',
        '口',
        '嘴'),
    'Other': (
        '기타',
        'その他',
        '其他'),
    'Key all': (
        '모두 키',
        'すべてキー',
        '全部设关键帧'),
    'Reset all': (
        '모두 초기화',
        'すべてリセット',
        '全部重置'),
    'Mirror L ↔ R': (
        'L ↔ R 미러',
        'L ↔ R ミラー',
        '镜像 L ↔ R'),
    'Sync': (
        '동기화',
        '同期',
        '同步'),
    '{} bones · {} with skin weights': (
        '본 {}개 · 스킨 웨이트 있음 {}개',
        'ボーン {} · スキンウェイトあり {}',
        '骨骼 {} 根 · 有蒙皮权重 {} 根'),
    '[{}] Suggested names for {} bones. Check the table, then apply.': (
        '[{}] 본 {}개의 이름을 제안했습니다. 표를 확인한 뒤 적용하세요.',
        '[{}] {} 本のボーン名を提案しました。表を確認してから適用してください。',
        '[{}] 已为 {} 根骨骼建议名称。请检查表格后应用。'),
    "Copied the standard AI prompt with {} bones. Paste the AI's JSON answer in the box.": (
        '본 {}개가 담긴 표준 AI 프롬프트를 복사했습니다. AI의 JSON 답변을 상자에 붙여 넣으세요.',
        '{} 本のボーンを含む標準 AI プロンプトをコピーしました。AI の JSON 回答をボックスに貼り付けてください。',
        '已复制包含 {} 根骨骼的标准 AI 提示词。请将 AI 的 JSON 回答粘贴到框中。'),
    "Copied the Advanced Skeleton AI prompt ({} · {} bones{}). Paste the AI's JSON answer in the box.": (
        'Advanced Skeleton AI 프롬프트를 복사했습니다 ({} · 본 {}개{}). AI의 JSON 답변을 상자에 붙여 넣으세요.',
        'Advanced Skeleton 用 AI プロンプトをコピーしました ({} · ボーン {}{})。AI の JSON 回答をボックスに貼り付けてください。',
        '已复制 Advanced Skeleton AI 提示词（{} · 骨骼 {} 根{}）。请将 AI 的 JSON 回答粘贴到框中。'),
    'Exported {} bones ({}) to {}': (
        '본 {}개 ({})를 {}에 내보냈습니다',
        'ボーン {} 本 ({}) を {} に書き出しました',
        '已将 {} 根骨骼（{}）导出到 {}'),
    'Loaded {} rename entries': (
        '이름 변경 항목 {}개를 불러왔습니다',
        '名前変更エントリを {} 件読み込みました',
        '已载入 {} 条重命名项'),
    ' · {} blocked (referenced/locked)': (
        ' · {}개 차단됨 (레퍼런스/잠김)',
        ' · {} 件ブロック (リファレンス / ロック)',
        ' · {} 个被阻止（引用 / 锁定）'),
    'Renamed {} joints ({} expressions, {} controls){}{}': (
        '조인트 {}개 이름 변경 (Expression {}개, 컨트롤러 {}개){}{}',
        'ジョイント {} 個の名前を変更 (Expression {}、コントローラー {}){}{}',
        '已重命名 {} 个关节（Expression {} 个，控制器 {} 个）{}{}'),
    'Restored {} original MMD bone names': (
        '원래 MMD 본 이름 {}개를 복원했습니다',
        '元の MMD ボーン名を {} 個復元しました',
        '已恢复 {} 个原始 MMD 骨骼名称'),
    ' · ⚠️ {} skinned bones protected ({})': (
        ' · ⚠️ 스킨된 본 {}개 보호됨 ({})',
        ' · ⚠️ スキン済みボーン {} 本を保護 ({})',
        ' · ⚠️ 已保护 {} 根蒙皮骨骼（{}）'),
    'Diagnosis done: {} bones · {} expressions to delete · {} rotations to reset': (
        '진단 완료: 삭제할 본 {}개 · Expression {}개 · 회전 초기화 {}개',
        '診断完了: 削除するボーン {} · Expression {} · 回転リセット {}',
        '诊断完成：将删除骨骼 {} 根 · Expression {} 个 · 重置旋转 {} 个'),
    "Copied the AI cleanup prompt ({} bones · {} expressions). Paste the AI's JSON answer in the box.": (
        'AI 정리 프롬프트를 복사했습니다 (본 {}개 · Expression {}개). AI의 JSON 답변을 상자에 붙여 넣으세요.',
        'AI 整理プロンプトをコピーしました (ボーン {} · Expression {})。AI の JSON 回答をボックスに貼り付けてください。',
        '已复制 AI 清理提示词（骨骼 {} 根 · Expression {} 个）。请将 AI 的 JSON 回答粘贴到框中。'),
    'Plan checked: {} bones · {} expressions to delete': (
        '계획 확인: 삭제할 본 {}개 · Expression {}개',
        'プラン確認: 削除するボーン {} · Expression {}',
        '计划已检查：将删除骨骼 {} 根 · Expression {} 个'),
    'Oriented {} joints (skipped {}, skin bindings {})': (
        '조인트 {}개 방향 정리 (건너뜀 {}, 스킨 바인딩 {})',
        'ジョイント {} 個の向きを設定 (スキップ {}、スキンバインド {})',
        '已定向 {} 个关节（跳过 {}，蒙皮绑定 {}）'),
    'Oriented {} joints to world (skipped {}, skin bindings {})': (
        '조인트 {}개를 월드 방향으로 정리 (건너뜀 {}, 스킨 바인딩 {})',
        'ジョイント {} 個をワールドに合わせました (スキップ {}、スキンバインド {})',
        '已将 {} 个关节对齐世界（跳过 {}，蒙皮绑定 {}）'),
    'Tweaked {} joints (skin bindings {})': (
        '조인트 {}개 미세 조정 (스킨 바인딩 {})',
        'ジョイント {} 個を微調整 (スキンバインド {})',
        '已微调 {} 个关节（蒙皮绑定 {}）'),
    'Created {} FK controls (skipped {} FK/IK, {} existing)': (
        'FK 컨트롤러 {}개 생성 (FK/IK {}개, 기존 {}개 건너뜀)',
        'FK コントローラーを {} 個作成 (FK/IK {}、既存 {} をスキップ)',
        '已创建 {} 个 FK 控制器（跳过 FK/IK {} 个，已有 {} 个）'),
    ' · skipped {}': (
        ' · {}개 건너뜀',
        ' · {} 件スキップ',
        ' · 跳过 {} 个'),
    'Removed Squash & Stretch from {} control(s)': (
        '컨트롤러 {}개에서 스쿼시 & 스트레치 제거',
        '{} 個のコントローラーからスカッシュ & ストレッチを削除',
        '已从 {} 个控制器移除挤压与拉伸'),
    'Detected {}: {} → {} → {}': (
        '{} 감지: {} → {} → {}',
        '{} を検出: {} → {} → {}',
        '检测到 {}：{} → {} → {}'),
    ' ({} warnings)': (
        ' (경고 {}개)',
        ' (警告 {} 件)',
        '（{} 条警告）'),
    'reused {} FK controls': (
        'FK 컨트롤러 {}개 재사용',
        'FK コントローラー {} 個を再利用',
        '复用 {} 个 FK 控制器'),
    "Built '{}' · {} · foot roll {} · IK follows {} · {}": (
        "'{}' 생성 · {} · 발 롤 {} · IK 따라감 {} · {}",
        '「{}」を作成 · {} · フットロール {} · IK 追従 {} · {}',
        '已生成“{}” · {} · 脚部滚动 {} · IK 跟随 {} · {}'),
    "IK Space '{}': applied {} · already OK {} · skipped {} · errors {}": (
        "IK 공간 '{}': 적용 {} · 이미 정상 {} · 건너뜀 {} · 오류 {}",
        'IK スペース「{}」: 適用 {} · 適用済み {} · スキップ {} · エラー {}',
        'IK 空间“{}”：已应用 {} · 已正常 {} · 跳过 {} · 错误 {}'),
    "Created Standalone Ball Roll '{}'": (
        "단독 볼 롤 '{}' 생성",
        '単独ボールロール「{}」を作成',
        '已创建独立脚掌滚动“{}”'),
    "Built '{}' · {} spine joints · {} · {}": (
        "'{}' 생성 · 척추 조인트 {}개 · {} · {}",
        '「{}」を作成 · 背骨ジョイント {} · {} · {}',
        '已生成“{}” · 脊椎关节 {} 个 · {} · {}'),
    'Upgraded {} spine rig(s) · {} already up to date': (
        '척추 리그 {}개 업그레이드 · {}개는 이미 최신',
        '背骨リグ {} 個をアップグレード · {} 個は最新',
        '已升级 {} 个脊椎绑定 · {} 个已是最新'),
    ' · {} warnings': (
        ' · 경고 {}개',
        ' · 警告 {} 件',
        ' · {} 条警告'),
    'Squash & Stretch removed from {}': (
        '{}에서 스쿼시 & 스트레치 제거됨',
        '{} からスカッシュ & ストレッチを削除しました',
        '已从 {} 移除挤压与拉伸'),
    'Squash & Stretch added/upgraded on {} limb(s), already current {}': (
        '팔다리 {}개에 스쿼시 & 스트레치 추가/업그레이드, 이미 최신 {}',
        '{} 個の手足にスカッシュ & ストレッチを追加 / アップグレード、最新 {}',
        '已为 {} 个肢体添加 / 升级挤压与拉伸，已是最新 {}'),
    'PV Follow added to {} limb(s)': (
        '팔다리 {}개에 PV Follow 추가',
        '{} 個の手足に PV Follow を追加',
        '已为 {} 个肢体添加 PV Follow'),
    'Restyled {} foot pivot controls on {}': (
        '발 피벗 컨트롤러 {}개를 {}에서 다시 꾸밈',
        '足ピボットコントローラー {} 個を {} で再スタイル',
        '已重新美化 {} 个脚部枢轴控制器（{}）'),
    'Restyled {} pivot controls on {} foot/feet': (
        '피벗 컨트롤러 {}개 다시 꾸밈 (발 {}개)',
        'ピボットコントローラー {} 個を再スタイル ({} 本の足)',
        '已重新美化 {} 个枢轴控制器（{} 只脚）'),
    'Selected {} foot pivot controls': (
        '발 피벗 컨트롤러 {}개 선택',
        '足ピボットコントローラーを {} 個選択',
        '已选择 {} 个脚部枢轴控制器'),
    'Biped guides: {} joints · fit the left (_L) and center joints to the mesh, then build': (
        '바이페드 가이드: 조인트 {}개 · 왼쪽(_L)과 중앙 조인트를 메시에 맞춘 뒤 빌드하세요',
        'バイペッドガイド: ジョイント {} · 左 (_L) と中央のジョイントをメッシュに合わせてからビルドしてください',
        '两足引导：{} 个关节 · 将左侧 (_L) 和中心关节对齐网格后生成'),
    'Re-oriented {} joints': (
        '조인트 {}개 방향 재설정',
        'ジョイント {} 個の向きを再設定',
        '已重新定向 {} 个关节'),
    'Biped built: {} limbs · {} finger controls{}': (
        '바이페드 완성: 팔다리 {}개 · 손가락 컨트롤러 {}개{}',
        'バイペッド完成: 手足 {} · 指コントローラー {}{}',
        '两足绑定完成：肢体 {} 个 · 手指控制器 {} 个{}'),
    'Biped rig removed · {} joints restored to rest': (
        '바이페드 리그 제거 · 조인트 {}개를 기본 자세로 복원',
        'バイペッドリグを削除 · ジョイント {} 個をレストポーズに復元',
        '已移除两足绑定 · {} 个关节恢复到静止姿势'),
    'Mirrored {} controls ({})': (
        '컨트롤러 {}개 미러 ({})',
        'コントローラー {} 個をミラー ({})',
        '已镜像 {} 个控制器（{}）'),
    'Mirrored shapes on {} existing controls': (
        '기존 컨트롤러 {}개의 모양을 미러',
        '既存コントローラー {} 個の形状をミラー',
        '已镜像 {} 个现有控制器的形状'),
    'Auto-colored {} controllers by side': (
        '컨트롤러 {}개를 좌우별로 자동 색칠',
        'コントローラー {} 個を左右で自動色分け',
        '已按左右为 {} 个控制器自动上色'),
    'CV edit: all CVs of {} controls selected (edit with W / E / R)': (
        'CV 편집: 컨트롤러 {}개의 모든 CV 선택 (W / E / R로 편집)',
        'CV 編集: {} 個のコントローラーの全 CV を選択 (W / E / R で編集)',
        'CV 编辑：已选择 {} 个控制器的全部 CV（用 W / E / R 编辑）'),
    'Object mode ({} controls selected)': (
        '오브젝트 모드 (컨트롤러 {}개 선택)',
        'オブジェクトモード (コントローラー {} 個を選択)',
        '对象模式（已选 {} 个控制器）'),
    'Scaled shape {:.0f}% · {} controllers': (
        '모양 크기 {:.0f}% · 컨트롤러 {}개',
        '形状スケール {:.0f}% · コントローラー {}',
        '形状缩放 {:.0f}% · {} 个控制器'),
    'Rotated shape {:+.0f}° ({}) · {} controllers': (
        '모양 회전 {:+.0f}° ({}) · 컨트롤러 {}개',
        '形状回転 {:+.0f}° ({}) · コントローラー {}',
        '形状旋转 {:+.0f}°（{}）· {} 个控制器'),
    'Replaced shape on {} controllers': (
        '컨트롤러 {}개의 모양 교체',
        'コントローラー {} 個の形状を置き換え',
        '已替换 {} 个控制器的形状'),
    'Styled {} controllers': (
        '컨트롤러 {}개 스타일 적용',
        'コントローラー {} 個にスタイルを適用',
        '已为 {} 个控制器应用样式'),
    'Created Eye Aim: {}': (
        '눈 조준 생성: {}',
        'アイエイムを作成: {}',
        '已创建眼睛瞄准：{}'),
    'Face Board: {} sliders · {} morphs · {} BS · anim kept {}': (
        '페이스 보드: 슬라이더 {}개 · 모프 {}개 · BS {}개 · 유지한 애니 {}',
        'フェイスボード: スライダー {} · モーフ {} · BS {} · 維持したアニメ {}',
        '面部面板：滑块 {} 个 · 变形 {} 个 · BS {} 个 · 保留动画 {}'),
    'Created {} facial joint controls (skipped {} existing)': (
        '얼굴 조인트 컨트롤러 {}개 생성 (기존 {}개 건너뜀)',
        '顔ジョイントコントローラーを {} 個作成 (既存 {} をスキップ)',
        '已创建 {} 个面部关节控制器（跳过已有 {} 个）'),
    'Selected {} facial group(s)': (
        '얼굴 그룹 {}개 선택',
        '顔グループを {} 個選択',
        '已选择 {} 个面部组'),
    'Facial layer shown': (
        '얼굴 레이어 표시',
        '顔レイヤーを表示',
        '已显示面部图层'),
    'Facial layer hidden': (
        '얼굴 레이어 숨김',
        '顔レイヤーを非表示',
        '已隐藏面部图层'),
    'Keyed {} morphs': (
        '모프 {}개에 키 설정',
        'モーフ {} 個にキーを設定',
        '已为 {} 个变形设关键帧'),
    'Reset {} morphs': (
        '모프 {}개 초기화',
        'モーフ {} 個をリセット',
        '已重置 {} 个变形'),
    'Mirrored {} L/R morph pair(s)': (
        'L/R 모프 {}쌍 미러',
        'L/R モーフ {} 組をミラー',
        '已镜像 {} 对 L/R 变形'),
    'Controls {} · master group {}\nControl groups {} · loose controls {} · constraint groups {}\nFacial {} · physics {} · empty groups {}': (
        '컨트롤러 {} · 마스터 그룹 {}\n컨트롤러 그룹 {} · 흩어진 컨트롤러 {} · Constraint 그룹 {}\n얼굴 {} · 물리 {} · 빈 그룹 {}',
        'コントローラー {} · マスターグループ {}\nコントローラーグループ {} · 未整理のコントローラー {} · コンストレイントグループ {}\n顔 {} · 物理 {} · 空のグループ {}',
        '控制器 {} · 主组 {}\n控制器组 {} · 散落控制器 {} · 约束组 {}\n面部 {} · 物理 {} · 空组 {}'),
    'yes': (
        '있음',
        'あり',
        '有'),
    'no': (
        '없음',
        'なし',
        '无'),
    'Organized into {} (Ctrls {}, Cons {}, Facial {}, Phys {}, Cleaned {})': (
        '{} 안으로 정리 (Ctrls {}, Cons {}, Facial {}, Phys {}, 정리됨 {})',
        '{} に整理 (Ctrls {}、Cons {}、Facial {}、Phys {}、クリーン {})',
        '已整理到 {}（Ctrls {}，Cons {}，Facial {}，Phys {}，已清理 {}）'),
    "Grouped {} item(s) into '{}'": (
        "항목 {}개를 '{}'로 그룹화",
        '{} 個の項目を「{}」にグループ化',
        '已将 {} 个项目分组到“{}”'),
    'Selected {} controllers': (
        '컨트롤러 {}개 선택',
        'コントローラー {} 個を選択',
        '已选择 {} 个控制器'),
    'Deleted {} empty rig group(s)': (
        '빈 리그 그룹 {}개 삭제',
        '空のリググループを {} 個削除',
        '已删除 {} 个空绑定组'),
    'Zeroed {} controller(s)': (
        '컨트롤러 {}개를 0으로',
        'コントローラー {} 個をゼロに',
        '已将 {} 个控制器归零'),
    "Channel lock '{}' on {} controller(s)": (
        "채널 잠금 '{}' · 컨트롤러 {}개",
        'チャンネルロック「{}」· コントローラー {}',
        '通道锁定“{}” · {} 个控制器'),
    'Copy AI prompt (standard)': (
        'AI 프롬프트 복사 (표준)',
        'AI プロンプトをコピー (標準)',
        '复制 AI 提示词（标准）'),
    'Copies the prompt and the full bone list for the standard naming.': (
        '표준 이름 규칙용 프롬프트와 전체 본 목록을 복사합니다.',
        '標準命名用のプロンプトとボーン一覧をすべてコピーします。',
        '复制标准命名用的提示词和完整骨骼列表。'),
    'Copy AI prompt (Advanced Skeleton)': (
        'AI 프롬프트 복사 (Advanced Skeleton)',
        'AI プロンプトをコピー (Advanced Skeleton)',
        '复制 AI 提示词（Advanced Skeleton）'),
    'Copies the prompt and bone list for Advanced Skeleton naming.': (
        'Advanced Skeleton 이름 규칙용 프롬프트와 본 목록을 복사합니다.',
        'Advanced Skeleton 命名用のプロンプトとボーン一覧をコピーします。',
        '复制 Advanced Skeleton 命名用的提示词和骨骼列表。'),
    'JSON → table': (
        'JSON → 표',
        'JSON → 表',
        'JSON → 表格'),
    'Open JSON file': (
        'JSON 파일 열기',
        'JSON ファイルを開く',
        '打开 JSON 文件'),
    'Save bone list (JSON)': (
        '본 목록 저장 (JSON)',
        'ボーン一覧を保存 (JSON)',
        '保存骨骼列表 (JSON)'),
    'Select bone of table row': (
        '표 행의 본 선택',
        '表の行のボーンを選択',
        '选择表格行对应的骨骼'),
    'Show axes': (
        '축 보이기',
        '軸を表示',
        '显示轴'),
    'Hide axes': (
        '축 숨기기',
        '軸を非表示',
        '隐藏轴'),
    'Orient to world': (
        '월드 방향으로',
        'ワールドに合わせる',
        '对齐世界'),
    'Select pivot controls': (
        '피벗 컨트롤러 선택',
        'ピボットコントローラーを選択',
        '选择枢轴控制器'),
    'Show / hide pivots': (
        '피벗 보이기 / 숨기기',
        'ピボットの表示 / 非表示',
        '显示 / 隐藏枢轴'),
    'Clean curve shapes (this foot)': (
        '커브 모양 정리 (이 발)',
        'カーブ形状を整える (この足)',
        '整理曲线形状（此脚）'),
    'Clean curve shapes (all feet)': (
        '커브 모양 정리 (모든 발)',
        'カーブ形状を整える (すべての足)',
        '整理曲线形状（所有脚）'),
    'Removes only the rig; the skeleton returns to its rest pose.': (
        '리그만 제거하고, 스켈레톤은 기본 자세로 돌아갑니다.',
        'リグのみを削除し、スケルトンはレストポーズに戻ります。',
        '仅移除绑定，骨架恢复到静止姿势。'),
    'Selects every CV of the controls. Edit with W / E / R.': (
        '컨트롤러의 모든 CV를 선택합니다. W / E / R로 편집하세요.',
        'コントローラーのすべての CV を選択します。W / E / R で編集します。',
        '选择控制器的全部 CV，用 W / E / R 编辑。'),
    'Face board view': (
        '페이스 보드 뷰',
        'フェイスボードビュー',
        '面部面板视图'),
    'A front camera window showing only the board': (
        '보드만 보여 주는 정면 카메라 창',
        'ボードだけを映す正面カメラのウィンドウ',
        '只显示面板的正面摄像机窗口'),
    'Eye aim control': (
        '눈 조준 컨트롤러',
        'アイエイムコントローラー',
        '眼睛瞄准控制器'),
    'Facial joint controls': (
        '얼굴 조인트 컨트롤러',
        '顔ジョイントコントローラー',
        '面部关节控制器'),
    'Select all controls': (
        '모든 컨트롤러 선택',
        'すべてのコントローラーを選択',
        '选择所有控制器'),
    'Reset selected to 0': (
        '선택한 것을 0으로',
        '選択をゼロに',
        '所选归零'),
    'Reset all to 0': (
        '모두 0으로',
        'すべてゼロに',
        '全部归零'),
    'Show controls': (
        '컨트롤러 보이기',
        'コントローラーを表示',
        '显示控制器'),
    'Hide controls': (
        '컨트롤러 숨기기',
        'コントローラーを非表示',
        '隐藏控制器'),
    'Lock scale + visibility': (
        '스케일 + 표시 잠금',
        'スケール + 表示をロック',
        '锁定缩放 + 可见性'),
    'Lock FK (translate + scale + vis)': (
        'FK 잠금 (이동 + 스케일 + 표시)',
        'FK ロック (移動 + スケール + 表示)',
        'FK 锁定（移动 + 缩放 + 可见性）'),
    'Unlock all channels': (
        '모든 채널 잠금 해제',
        'すべてのチャンネルのロック解除',
        '解锁所有通道'),
    'Scanned {} joints ({} skinned)': (
        '조인트 {}개 스캔 (스킨 {}개)',
        'ジョイント {} 個をスキャン (スキン {})',
        '已扫描 {} 个关节（蒙皮 {} 个）'),
    ' · {} skipped (skinned)': (
        ' · {}개 건너뜀 (스킨됨)',
        ' · {} 件スキップ (スキン済み)',
        ' · 跳过 {} 个（已蒙皮）'),
    'Local axes on: {} joints': (
        '로컬 축 켜짐: 조인트 {}개',
        'ローカル軸オン: ジョイント {}',
        '局部轴已显示：{} 个关节'),
    'Local axes off: {} joints': (
        '로컬 축 꺼짐: 조인트 {}개',
        'ローカル軸オフ: ジョイント {}',
        '局部轴已隐藏：{} 个关节'),
    "Could not auto-detect joints for '{}'.": (
        "'{}'의 조인트를 자동 감지하지 못했습니다.",
        '「{}」のジョイントを自動検出できませんでした。',
        '无法自动检测“{}”的关节。'),
    'took over {} FK controls': (
        'FK 컨트롤러 {}개 이어받음',
        'FK コントローラー {} 個を引き継ぎ',
        '继承了 {} 个 FK 控制器'),
    'Spine detected: {} → {} ({} joints)': (
        '척추 감지: {} → {} (조인트 {}개)',
        '背骨を検出: {} → {} (ジョイント {})',
        '检测到脊椎：{} → {}（{} 个关节）'),
    'Squash & stretch upgraded on {}{}': (
        '{}의 스쿼시 & 스트레치 업그레이드{}',
        '{} のスカッシュ & ストレッチをアップグレード{}',
        '已升级 {} 的挤压与拉伸{}'),
    'Squash & stretch added on {}{}': (
        '{}에 스쿼시 & 스트레치 추가{}',
        '{} にスカッシュ & ストレッチを追加{}',
        '已为 {} 添加挤压与拉伸{}'),
    'Line Width reset to default on {} controllers': (
        '컨트롤러 {}개의 선 두께를 기본값으로',
        'コントローラー {} 個の線の太さを既定に戻しました',
        '已将 {} 个控制器的线宽恢复默认'),
    'Line Width {:.1f} on {} controllers': (
        '선 두께 {:.1f} · 컨트롤러 {}개',
        '線の太さ {:.1f} · コントローラー {}',
        '线宽 {:.1f} · {} 个控制器'),
    'Color applied to {} controllers': (
        '컨트롤러 {}개에 색 적용',
        'コントローラー {} 個に色を適用',
        '已为 {} 个控制器应用颜色'),
    'No blendshape node.': (
        'blendShape 노드가 없습니다.',
        'blendShape ノードがありません。',
        '没有 blendShape 节点。'),
    'No morphs match the filter.': (
        '필터에 맞는 모프가 없습니다.',
        'フィルターに一致するモーフがありません。',
        '没有符合筛选条件的变形。'),
    'Controls shown: {}': (
        '컨트롤러 표시: {}',
        'コントローラーを表示: {}',
        '已显示控制器：{}'),
    'Controls hidden: {}': (
        '컨트롤러 숨김: {}',
        'コントローラーを非表示: {}',
        '已隐藏控制器：{}'),
    'Error: {}': (
        '오류: {}',
        'エラー: {}',
        '错误：{}'),
    'Line width {:.1f} · {} controls': (
        '선 두께 {:.1f} · 컨트롤러 {}개',
        '線の太さ {:.1f} · コントローラー {}',
        '线宽 {:.1f} · {} 个控制器'),
    'MMD Studio could not be loaded: {}': (
        'MMD Studio를 불러올 수 없습니다: {}',
        'MMD Studio を読み込めません: {}',
        '无法加载 MMD Studio：{}'),
    'Default': (
        '기본',
        '既定',
        '默认'),
    'Left Leg': (
        '왼쪽 다리',
        '左脚',
        '左腿'),
    'Right Leg': (
        '오른쪽 다리',
        '右脚',
        '右腿'),
    'Left Arm': (
        '왼쪽 팔',
        '左腕',
        '左臂'),
    'Right Arm': (
        '오른쪽 팔',
        '右腕',
        '右臂'),
    'Red (L)': (
        '빨강 (L)',
        '赤 (L)',
        '红 (L)'),
    'Coral': (
        '코랄',
        'コーラル',
        '珊瑚'),
    'Orange': (
        '주황',
        'オレンジ',
        '橙'),
    'Yellow (C)': (
        '노랑 (C)',
        '黄 (C)',
        '黄 (C)'),
    'Lime': (
        '라임',
        'ライム',
        '青柠'),
    'Green': (
        '초록',
        '緑',
        '绿'),
    'Cyan': (
        '청록',
        'シアン',
        '青'),
    'Sky': (
        '하늘',
        '空色',
        '天蓝'),
    'Blue (R)': (
        '파랑 (R)',
        '青 (R)',
        '蓝 (R)'),
    'Purple': (
        '보라',
        '紫',
        '紫'),
    'Pink': (
        '분홍',
        'ピンク',
        '粉'),
    'White': (
        '흰색',
        '白',
        '白'),
    'Circle': (
        '원',
        '円',
        '圆形'),
    'Cube': (
        '큐브',
        'キューブ',
        '立方体'),
    'Square': (
        '사각형',
        '四角',
        '方形'),
    'Diamond': (
        '다이아몬드',
        'ダイヤ',
        '菱形'),
    'Triangle': (
        '삼각형',
        '三角',
        '三角形'),
    'Cross': (
        '십자',
        '十字',
        '十字'),
    'Arrow': (
        '화살표',
        '矢印',
        '箭头'),
    'Four Arrows': (
        '4방향 화살표',
        '4 方向矢印',
        '四向箭头'),
    'Pin': (
        '핀',
        'ピン',
        '图钉'),
    'Foot': (
        '발',
        '足',
        '脚'),
    'Pick the hand (wrist) joint first.': (
        '먼저 손(손목) 조인트를 지정하세요.',
        '先に手 (手首) ジョイントを指定してください。',
        '请先指定手（手腕）关节。'),
    'Some fingers have no control; those joints are driven directly.': (
        '컨트롤러가 없는 손가락이 있어 그 조인트는 직접 구동됩니다.',
        'コントローラーのない指があるため、そのジョイントは直接駆動されます。',
        '部分手指没有控制器，这些关节将被直接驱动。'),
    'This hand already has a finger roll.': (
        '이 손에는 이미 손가락 롤이 있습니다.',
        'この手にはすでにフィンガーロールがあります。',
        '此手已有手指滚动。'),
    'This hand already has a finger roll. Remove it first.': (
        '이 손에는 이미 손가락 롤이 있습니다. 먼저 제거하세요.',
        'この手にはすでにフィンガーロールがあります。先に削除してください。',
        '此手已有手指滚动，请先移除。'),
    'Hand: {}  (side {})': (
        '손: {}  (방향 {})',
        '手: {}  (サイド {})',
        '手：{}（侧 {}）'),
    'Found by: {}': (
        '찾은 방법: {}',
        '検出方法: {}',
        '识别方式：{}'),
    'Drives {} finger controls and {} joints directly': (
        '손가락 컨트롤러 {}개 + 조인트 {}개를 직접 구동',
        '指コントローラー {} 個 + ジョイント {} 個を直接駆動',
        '驱动 {} 个手指控制器，直接驱动 {} 个关节'),
    'No finger controls found: joints are driven directly. If you want finger controls, make them first (FK Controls page), then build the finger roll.': (
        '손가락 컨트롤러가 없어 조인트를 직접 구동합니다. 손가락 컨트롤러가 필요하면 먼저 만들고(FK 컨트롤러 페이지) 손가락 롤을 만드세요.',
        '指コントローラーがないため、ジョイントを直接駆動します。指コントローラーが必要なら先に作成 (FK コントローラーページ) してからフィンガーロールを作ってください。',
        '没有手指控制器，将直接驱动关节。如需手指控制器，请先创建（FK 控制器页面），再生成手指滚动。'),
    'No fingers found.': (
        '손가락을 찾지 못했습니다.',
        '指が見つかりません。',
        '未找到手指。'),
    'No finger chains (2+ joints) were found under {}.': (
        '{} 아래에서 손가락 체인(조인트 2개 이상)을 찾지 못했습니다.',
        '{} の下に指チェーン (ジョイント 2 個以上) が見つかりません。',
        '在 {} 下未找到手指链（2 个以上关节）。'),
    'Only {} fingers found.': (
        '손가락이 {}개만 발견됨.',
        '指が {} 本しか見つかりません。',
        '只找到 {} 根手指。'),
    '{} already has an input on offsetParentMatrix.': (
        '{}의 offsetParentMatrix에 이미 연결이 있습니다.',
        '{} の offsetParentMatrix にはすでに入力があります。',
        '{} 的 offsetParentMatrix 已有输入。'),
    '{} is driven by something else and is skipped.': (
        '{}은(는) 다른 노드가 구동 중이라 건너뜁니다.',
        '{} は別のノードで駆動されているためスキップします。',
        '{} 已被其他节点驱动，跳过。'),
    'IK/FK switching arms and legs with foot roll and finger grip.': (
        'IK/FK 전환 팔다리, 발 롤과 손가락 쥐기 포함.',
        'IK/FK 切り替えの手足 (フットロールと指の握り付き)。',
        '可切换 IK/FK 的四肢，带脚部滚动与手指握拳。'),
    '4. Finger roll (grip)': (
        '4. 손가락 롤 (쥐기)',
        '4. フィンガーロール (握り)',
        '4. 手指滚动（握拳）'),
    'One hand controller closes, relaxes and spreads every finger at once. If you want finger controls, make them first (FK Controls page): the grip is added on top and their channels stay free for keys.': (
        '손 컨트롤러 하나로 모든 손가락을 한 번에 쥐고, 풀고, 벌립니다. 손가락 컨트롤러가 필요하면 먼저 만드세요(FK 컨트롤러 페이지). 쥐기는 그 위에 더해지고 컨트롤러 채널은 키 작업용으로 비어 있습니다.',
        '1 つの手のコントローラーで全部の指をまとめて握る・緩める・開くことができます。指コントローラーが必要なら先に作成してください (FK コントローラーページ)。握りはその上に加算され、コントローラーのチャンネルはキー用に空いたままです。',
        '一个手部控制器即可同时握紧、放松、张开所有手指。如需手指控制器，请先创建（FK 控制器页面）：握拳会叠加在其上，控制器通道仍可自由设关键帧。'),
    'Hand': (
        '손',
        '手',
        '手'),
    'Controller size': (
        '컨트롤러 크기',
        'コントローラーのサイズ',
        '控制器大小'),
    'Advanced: per-finger curl, flip, remove': (
        '고급: 손가락별 굽힘, 방향 뒤집기, 제거',
        '詳細: 指ごとの曲げ、向きの反転、削除',
        '高级：单指弯曲、翻转、移除'),
    'Finger roll reset': (
        '손가락 롤 초기화됨',
        'フィンガーロールをリセットしました',
        '已重置手指滚动'),
    'Wrist joint (手首 / Hand)': (
        '손목 조인트 (手首 / Hand)',
        '手首ジョイント (手首 / Hand)',
        '手腕关节（手首 / Hand）'),
    'Angles at value 10 (FistAngle, CurlAngle, SpreadAngle, RelaxAngle) are on the controller in the Channel Box.': (
        '값 10일 때의 각도(FistAngle, CurlAngle, SpreadAngle, RelaxAngle)는 채널 박스의 컨트롤러 속성에 있습니다.',
        '値 10 のときの角度 (FistAngle, CurlAngle, SpreadAngle, RelaxAngle) はチャンネルボックスのコントローラーにあります。',
        '数值为 10 时的角度（FistAngle、CurlAngle、SpreadAngle、RelaxAngle）在通道盒的控制器属性中。'),
    'No finger roll yet (build one or press Refresh).': (
        '손가락 롤이 없습니다 (만들거나 새로고침을 누르세요).',
        'フィンガーロールがありません (作成するか「更新」を押してください)。',
        '还没有手指滚动（请生成或点击“刷新”）。'),
    'Detect fingers': (
        '손가락 감지',
        '指を検出',
        '检测手指'),
    'Build finger roll': (
        '손가락 롤 만들기',
        'フィンガーロールを作成',
        '生成手指滚动'),
    'Flip curl direction': (
        '굽힘 방향 뒤집기',
        '曲げ方向を反転',
        '翻转弯曲方向'),
    'Use this if Fist bends the fingers backward.': (
        'Fist를 올렸을 때 손가락이 뒤로 꺾이면 사용하세요.',
        'Fist で指が逆に反る場合に使います。',
        '如果 Fist 让手指向后弯，请使用此项。'),
    "Built finger roll '{}' · {} fingers · {} controls driven · palm side: {}": (
        "손가락 롤 '{}' 생성 · 손가락 {}개 · 구동 {}개 · 손바닥 판단: {}",
        'フィンガーロール「{}」を作成 · 指 {} 本 · 駆動 {} 個 · 手のひら判定: {}',
        '已生成手指滚动“{}” · 手指 {} 根 · 驱动 {} 个 · 掌心判断：{}'),
    'Curl direction flipped on {}': (
        '{}의 굽힘 방향을 뒤집었습니다',
        '{} の曲げ方向を反転しました',
        '已翻转 {} 的弯曲方向'),
    'Finger roll removed: {}': (
        '손가락 롤 제거됨: {}',
        'フィンガーロールを削除: {}',
        '已移除手指滚动：{}'),
    'Left hand': (
        '왼손',
        '左手',
        '左手'),
    'Right hand': (
        '오른손',
        '右手',
        '右手'),
    'Fingers detected: {} ({} to drive)': (
        '손가락 감지: {}개 (구동 대상 {}개)',
        '指を検出: {} 本 (駆動対象 {})',
        '检测到手指：{} 根（驱动 {} 个）'),
    'name': (
        '이름',
        '名前',
        '名称'),
    'name + geometry': (
        '이름 + 위치',
        '名前 + 位置',
        '名称 + 位置'),
    'geometry': (
        '위치',
        '位置',
        '位置'),
    'rest bend of the fingers': (
        '손가락의 기본 굽힘',
        '指の初期の曲がり',
        '手指的自然弯曲'),
    'palm faces down (T / A pose)': (
        '손바닥이 아래 (T / A 포즈)',
        '手のひらが下向き (T / A ポーズ)',
        '掌心朝下（T / A 姿势）'),
    'thumb position': (
        '엄지 위치',
        '親指の位置',
        '拇指位置'),
    'default': (
        '기본값',
        '既定',
        '默认'),
    'Thumb': (
        '엄지',
        '親指',
        '拇指'),
    'Index finger': (
        '검지',
        '人差し指',
        '食指'),
    'Middle finger': (
        '중지',
        '中指',
        '中指'),
    'Ring finger': (
        '약지',
        '薬指',
        '无名指'),
    'Pinky': (
        '새끼손가락',
        '小指',
        '小指'),
    'The JSON did not match any morph of this blendshape node.': (
        'JSON이 이 blendShape 노드의 모프와 하나도 맞지 않습니다.',
        'JSON がこの blendShape ノードのモーフと 1 つも一致しません。',
        'JSON 与此 blendShape 节点的任何变形都不匹配。'),
    'No JSON found in the AI answer.': (
        'AI 답변에서 JSON을 찾지 못했습니다.',
        'AI の回答に JSON が見つかりません。',
        'AI 回答中未找到 JSON。'),
    '{} of {} morphs planned · {} sliders · {} skipped': (
        '모프 {}/{}개 배치 계획 · 슬라이더 {}개 · 제외 {}개',
        'モーフ {}/{} 件を配置 · スライダー {} · 除外 {}',
        '已规划 {}/{} 个变形 · 滑块 {} 个 · 跳过 {} 个'),
    'Unexpected JSON shape: use {"morphs": [...]}.': (
        'JSON 형식이 다릅니다: {"morphs": [...]} 형식을 사용하세요.',
        'JSON の形式が違います: {"morphs": [...]} を使ってください。',
        'JSON 格式不对：请使用 {"morphs": [...]}。'),
    'The AI answer is not valid JSON: {}': (
        'AI 답변이 올바른 JSON이 아닙니다: {}',
        'AI の回答が正しい JSON ではありません: {}',
        'AI 回答不是有效的 JSON：{}'),
    'Not in the answer (automatic placement): {}': (
        '답변에 없음 (자동 배치): {}',
        '回答にないもの (自動配置): {}',
        '回答中缺少（自动放置）：{}'),
    'Unknown morph names ignored: {}': (
        '없는 모프 이름은 무시: {}',
        '存在しないモーフ名は無視: {}',
        '忽略未知变形名：{}'),
    'Unknown roles → Other: {}': (
        '알 수 없는 역할 → 기타: {}',
        '不明な役割 → その他: {}',
        '未知角色 → 其他：{}'),
    'Listed twice, first answer kept: {}': (
        '두 번 나옴, 첫 번째 답 사용: {}',
        '2 回指定、最初の回答を採用: {}',
        '重复出现，保留第一个：{}'),
    'Roles used twice → moved to Extra: {}': (
        '중복 역할 → Extra로 이동: {}',
        '重複した役割 → Extra へ移動: {}',
        '角色重复 → 移到 Extra：{}'),
    '2. AI layout (most accurate)': (
        '2. AI 배치 (가장 정확)',
        '2. AI レイアウト (最も正確)',
        '2. AI 布局（最准确）'),
    'Morphs in the wrong place? Let an AI chat decide: copy the prompt, paste it into ChatGPT / Claude / Gemini, paste its JSON answer below, then Apply. The layout is saved on the blendshape node and every rebuild uses it.': (
        '모프가 엉뚱한 곳에 있나요? AI 채팅에 맡기세요: 프롬프트를 복사해 ChatGPT / Claude / Gemini에 붙여 넣고, JSON 답변을 아래에 붙여 넣은 뒤 적용하세요. 배치는 blendShape 노드에 저장되어 다시 만들 때마다 사용됩니다.',
        'モーフの位置がおかしい場合は AI チャットに任せましょう: プロンプトをコピーして ChatGPT / Claude / Gemini に貼り付け、JSON の回答を下に貼り付けてから適用します。レイアウトは blendShape ノードに保存され、再作成のたびに使われます。',
        '变形位置不对？交给 AI 聊天决定：复制提示词，粘贴到 ChatGPT / Claude / Gemini，再把 JSON 回答粘贴到下方并应用。布局保存在 blendShape 节点上，每次重建都会使用。'),
    'No AI layout yet: the board guesses from morph names.': (
        'AI 배치 없음: 보드가 모프 이름으로 추측합니다.',
        'AI レイアウトなし: ボードはモーフ名から推測します。',
        '暂无 AI 布局：面板根据变形名称推测。'),
    'Paste the JSON answer from the AI here, e.g. {"morphs": [{"name": "mabataki", "role": "Blink"}]}': (
        'AI의 JSON 답변을 여기에 붙여 넣으세요. 예: {"morphs": [{"name": "mabataki", "role": "Blink"}]}',
        'AI の JSON 回答をここに貼り付けます。例: {"morphs": [{"name": "mabataki", "role": "Blink"}]}',
        '在此粘贴 AI 的 JSON 回答，例如 {"morphs": [{"name": "mabataki", "role": "Blink"}]}'),
    '3. Morph sliders': (
        '3. 모프 슬라이더',
        '3. モーフスライダー',
        '3. 变形滑块'),
    'Clear AI layout (back to automatic)': (
        'AI 배치 지우기 (자동으로 돌아가기)',
        'AI レイアウトを消去 (自動に戻す)',
        '清除 AI 布局（恢复自动）'),
    'Paste the JSON answer from the AI first.': (
        '먼저 AI의 JSON 답변을 붙여 넣으세요.',
        '先に AI の JSON 回答を貼り付けてください。',
        '请先粘贴 AI 的 JSON 回答。'),
    'AI layout cleared. Rebuild the board to go back to automatic placement.': (
        'AI 배치를 지웠습니다. 보드를 다시 만들면 자동 배치로 돌아갑니다.',
        'AI レイアウトを消去しました。ボードを再作成すると自動配置に戻ります。',
        '已清除 AI 布局。重建面板即可恢复自动放置。'),
    'Copy AI prompt': (
        'AI 프롬프트 복사',
        'AI プロンプトをコピー',
        '复制 AI 提示词'),
    'Copies every morph (name, Japanese name, PMX panel) and the list of board roles.': (
        '모든 모프(이름, 일본어 이름, PMX 패널)와 보드 역할 목록을 복사합니다.',
        'すべてのモーフ (名前、日本語名、PMX パネル) とボードの役割一覧をコピーします。',
        '复制所有变形（名称、日文名、PMX 面板）和面板角色列表。'),
    'Paste answer': (
        '답변 붙여 넣기',
        '回答を貼り付け',
        '粘贴回答'),
    'Paste the clipboard into the box below.': (
        '클립보드 내용을 아래 상자에 붙여 넣습니다.',
        'クリップボードの内容を下のボックスに貼り付けます。',
        '将剪贴板内容粘贴到下方框中。'),
    'Check': (
        '확인',
        '確認',
        '检查'),
    'Shows what goes where without changing the scene.': (
        '장면을 바꾸지 않고 어떤 모프가 어디로 가는지 보여 줍니다.',
        'シーンを変えずに、どのモーフがどこに入るかを表示します。',
        '不改动场景，只显示各变形的放置位置。'),
    'Apply and build board': (
        '적용하고 보드 만들기',
        '適用してボードを作成',
        '应用并生成面板'),
    'Morphs {} · facial joints {} (eyes {}, brows {}, teeth {}, tongue {})': (
        '모프 {} · 얼굴 조인트 {} (눈 {}, 눈썹 {}, 이 {}, 혀 {})',
        'モーフ {} · 顔ジョイント {} (目 {}、眉 {}、歯 {}、舌 {})',
        '变形 {} · 面部关节 {}（眼 {}，眉 {}，牙 {}，舌 {}）'),
    ' · AI layout ({} morphs)': (
        ' · AI 배치 (모프 {}개)',
        ' · AI レイアウト (モーフ {})',
        ' · AI 布局（{} 个变形）'),
    'Copied the AI prompt ({} morphs). Paste it into an AI chat, then paste the JSON answer below.': (
        'AI 프롬프트를 복사했습니다 (모프 {}개). AI 채팅에 붙여 넣은 뒤 JSON 답변을 아래에 붙여 넣으세요.',
        'AI プロンプトをコピーしました (モーフ {})。AI チャットに貼り付けてから、JSON の回答を下に貼り付けてください。',
        '已复制 AI 提示词（{} 个变形）。粘贴到 AI 聊天后，把 JSON 回答粘贴到下方。'),
    'AI layout checked: {} sliders · {} skipped': (
        'AI 배치 확인: 슬라이더 {}개 · 제외 {}개',
        'AI レイアウトを確認: スライダー {} · 除外 {}',
        'AI 布局已检查：滑块 {} 个 · 跳过 {} 个'),
    'AI layout saved on {}: {} morphs ({} sliders). Rebuilds use it.': (
        '{}에 AI 배치 저장됨: 모프 {}개 (슬라이더 {}개). 다시 만들 때도 사용됩니다.',
        '{} に AI レイアウトを保存: モーフ {} (スライダー {})。再作成時も使われます。',
        'AI 布局已保存在 {}：{} 个变形（{} 个滑块）。重建时也会使用。'),
    'Nose / cheeks': (
        '코 / 볼',
        '鼻 / 頬',
        '鼻 / 脸颊'),
    'Teeth / tongue': (
        '이 / 혀',
        '歯 / 舌',
        '牙齿 / 舌头'),
    '3ds Max (dark)': (
        '3ds Max (다크)',
        '3ds Max (ダーク)',
        '3ds Max（深色）'),
    'Maya default': (
        'Maya 기본',
        'Maya 標準',
        'Maya 默认'),
    'Color theme': (
        '색상 테마',
        'カラーテーマ',
        '配色主题'),
    'Window colors. 3ds Max: dark panels, rollout title bars and blue highlights.': (
        '창 색상. 3ds Max: 어두운 패널, 롤아웃 제목 막대, 파란 강조색.',
        'ウィンドウの配色。3ds Max: 暗いパネル、ロールアウトのタイトルバー、青いハイライト。',
        '窗口配色。3ds Max：深色面板、卷展栏标题栏、蓝色高亮。'),
}


# ---------------------------------------------------------------------------
# KALLOS Beta v0.0.1 additions
# ---------------------------------------------------------------------------
TR.update({
    '4  Animate': (
        '4  애니메이트',
        '4  アニメート',
        '4  动画'),
    'Picker': (
        '피커',
        'ピッカー',
        '拾取器'),
    'Apex Overlap': (
        'Apex 오버랩',
        'Apex オーバーラップ',
        'Apex 重叠'),
    'Animation picker: click buttons to select controls. AI can lay the buttons out for you.': (
        '애니메이션 피커: 버튼을 클릭해 컨트롤러를 선택합니다. AI가 버튼 배치를 대신 해 줄 수 있습니다.',
        'アニメーションピッカー: ボタンをクリックしてコントローラーを選択します。AI がボタンを配置することもできます。',
        '动画拾取器：点击按钮选择控制器。也可以让 AI 自动排列按钮。'),
    'Overlap, spring physics and surface jiggle for tails, hair, cloth and more.': (
        '꼬리·머리카락·옷자락 등을 위한 오버랩, 스프링 물리, 표면 지글.',
        '尻尾・髪・布などのためのオーバーラップ、スプリング物理、サーフェスジグル。',
        '适用于尾巴、头发、布料等的重叠、弹簧物理和表面抖动。'),
    'Animate with the picker': (
        '피커로 애니메이션',
        'ピッカーでアニメーション',
        '用拾取器做动画'),
    'Open Picker, pick the root control and let AI Assign lay out the buttons.': (
        '피커를 열고 루트 컨트롤러를 선택한 뒤 AI Assign으로 버튼을 배치합니다.',
        'ピッカーを開き、ルートコントローラーを選んで AI Assign でボタンを配置します。',
        '打开拾取器，选择根控制器，然后用 AI Assign 排列按钮。'),
    'Experimental': (
        '실험적 기능',
        '実験的機能',
        '实验性功能'),
    'Experimental feature: results may change in later versions.': (
        '실험적 기능입니다: 이후 버전에서 결과가 달라질 수 있습니다.',
        '実験的機能です: 今後のバージョンで結果が変わる可能性があります。',
        '实验性功能：结果可能会在后续版本中改变。'),
    'Beta version: please report problems.': (
        '베타 버전입니다: 문제가 있으면 알려 주세요.',
        'ベータ版です: 問題があればお知らせください。',
        '测试版：如有问题请反馈。'),
    'BONE2CTRL turns an MMD / VRM model into an animation-ready Maya rig. Do the steps in order; each one has its own page in the menu on the left. Hover over any button to see what it does.': (
        'BONE2CTRL은 MMD / VRM 모델을 애니메이션용 Maya 리그로 바꿔 줍니다. 단계를 순서대로 진행하세요. 각 단계는 왼쪽 메뉴에 자기 페이지가 있습니다. 버튼 위에 마우스를 올리면 설명이 나옵니다.',
        'BONE2CTRL は MMD / VRM モデルをアニメーション用の Maya リグに変換します。手順を順番に進めてください。各手順は左のメニューにページがあります。ボタンにマウスを乗せると説明が表示されます。',
        'BONE2CTRL 可将 MMD / VRM 模型变成可直接做动画的 Maya 绑定。请按顺序完成各步骤，每一步在左侧菜单都有对应页面。鼠标悬停在按钮上可查看说明。'),
    'Bring a PMX / PMD / VRM / FBX model into Maya and fix missing textures.': (
        'PMX / PMD / VRM / FBX 모델을 Maya로 가져오고 빠진 텍스처를 복구합니다.',
        'PMX / PMD / VRM / FBX モデルを Maya に読み込み、見つからないテクスチャを修復します。',
        '将 PMX / PMD / VRM / FBX 模型导入 Maya 并修复丢失的贴图。'),
    'Ready · the mouse wheel never changes values · one slider drag = one undo · Ctrl+Z / Ctrl+Y move sliders too': (
        '준비됨 · 마우스 휠로 값이 바뀌지 않음 · 슬라이더 한 번 드래그 = 실행 취소 한 번 · Ctrl+Z / Ctrl+Y로 슬라이더도 되돌아감',
        '準備完了 · マウスホイールで値は変わりません · スライダー 1 回のドラッグ = 取り消し 1 回 · Ctrl+Z / Ctrl+Y でスライダーも戻ります',
        '就绪 · 鼠标滚轮不会改变数值 · 拖动一次滑块 = 一次撤销 · Ctrl+Z / Ctrl+Y 也会还原滑块'),
    'Ctrl+Z / Ctrl+Y also move the sliders back and forth with the scene.': (
        'Ctrl+Z / Ctrl+Y를 누르면 씬과 함께 슬라이더도 이전 / 다음 값으로 움직입니다.',
        'Ctrl+Z / Ctrl+Y でシーンと一緒にスライダーも前後の値に戻ります。',
        'Ctrl+Z / Ctrl+Y 会让滑块随场景一起回到之前 / 之后的数值。'),
    'Picker and Apex Overlap are in the 4 Animate section of the menu.': (
        '피커와 Apex 오버랩은 메뉴의 4 애니메이트 항목에 있습니다.',
        'ピッカーと Apex オーバーラップはメニューの 4 アニメートにあります。',
        '拾取器和 Apex 重叠位于菜单的 4 动画 部分。'),
    'Loading…': (
        '불러오는 중…',
        '読み込み中…',
        '正在加载…'),
    'Could not load this tool: {}': (
        '이 도구를 불러올 수 없습니다: {}',
        'このツールを読み込めません: {}',
        '无法加载此工具：{}'),
    # --- VRM import -----------------------------------------------------------------
    'Drop a PMX / PMD / VRM / FBX / OBJ / USD / ABC … file on this tab': (
        'PMX / PMD / VRM / FBX / OBJ / USD / ABC … 파일을 이 탭에 놓으세요',
        'PMX / PMD / VRM / FBX / OBJ / USD / ABC … ファイルをこのタブにドロップ',
        '将 PMX / PMD / VRM / FBX / OBJ / USD / ABC … 文件拖到此页'),
    'VRM import (VRM 0.x / 1.0 / glTF)': (
        'VRM 가져오기 (VRM 0.x / 1.0 / glTF)',
        'VRM 読み込み (VRM 0.x / 1.0 / glTF)',
        'VRM 导入 (VRM 0.x / 1.0 / glTF)'),
    'Toon (MToon look)': (
        '툰 (MToon 느낌)',
        'トゥーン (MToon 風)',
        '卡通 (MToon 效果)'),
    'Standard Surface': (
        'Standard Surface',
        'Standard Surface',
        'Standard Surface'),
    'Toon: the shadow side gets the MToon shade color instead of going black.': (
        '툰: 그림자 쪽이 검게 빠지지 않고 MToon 음영색으로 표시됩니다.',
        'トゥーン: 影側が黒くならず MToon の影色になります。',
        '卡通：阴影面使用 MToon 阴影色，而不是变黑。'),
    'Material look': (
        '재질 표현',
        'マテリアルの見た目',
        '材质效果'),
    'Shared (exact, recommended)': (
        '공유 (원본 그대로, 권장)',
        '共有 (元データどおり・推奨)',
        '共享（与原始一致，推荐）'),
    'Full (one connected mesh, easier to edit)': (
        '전체 (연결된 메시, 편집하기 쉬움)',
        '完全 (つながったメッシュ・編集しやすい)',
        '完全（连通网格，便于编辑）'),
    'None (glTF topology as is)': (
        '없음 (glTF 토폴로지 그대로)',
        'なし (glTF のトポロジーのまま)',
        '无（保持 glTF 拓扑）'),
    'Mesh welding': (
        '메시 용접',
        'メッシュの結合',
        '网格焊接'),
    'Rename humanoid bones to BONE2CTRL standard names': (
        '휴머노이드 본을 BONE2CTRL 표준 이름으로 변경',
        'ヒューマノイドボーンを BONE2CTRL 標準名に変更',
        '将人形骨骼重命名为 BONE2CTRL 标准名称'),
    'Hips, Spine, UpperArm_L, Thigh_L … so Arms & Legs, Spine and Picker find them at once. The original name is kept in the Original name attribute.': (
        'Hips, Spine, UpperArm_L, Thigh_L … 로 바꿔 팔·다리, 척추, 피커가 바로 찾을 수 있게 합니다. 원래 이름은 Original name 속성에 보관됩니다.',
        'Hips, Spine, UpperArm_L, Thigh_L … に変更し、腕と脚・背骨・ピッカーがすぐに見つけられるようにします。元の名前は Original name 属性に残ります。',
        '改为 Hips、Spine、UpperArm_L、Thigh_L …，让手臂与腿、脊柱和拾取器能直接找到。原名称保存在 Original name 属性中。'),
    'Expression controller drives blendShapes': (
        '표정 컨트롤러가 blendShape 구동',
        '表情コントローラーで blendShape を駆動',
        '表情控制器驱动 blendShape'),
    'VRM_Expressions node (Happy, Aa, Blink …). Turn off to drive morphs only from the Face page.': (
        'VRM_Expressions 노드 (Happy, Aa, Blink …). 얼굴 페이지에서만 모프를 움직이려면 끄세요.',
        'VRM_Expressions ノード (Happy, Aa, Blink …)。顔ページだけでモーフを動かすならオフにしてください。',
        'VRM_Expressions 节点（Happy、Aa、Blink …）。若只想在面部页面驱动变形，请关闭。'),
    'Import animation (VRMA / glTF)': (
        '애니메이션 가져오기 (VRMA / glTF)',
        'アニメーションを読み込む (VRMA / glTF)',
        '导入动画 (VRMA / glTF)'),
    'VRM is in meters: it is imported in centimeters (x100) times Scale. Textures packed in the file are extracted next to it (or to the cache folder).': (
        'VRM은 미터 단위이므로 센티미터(x100) × 배율로 가져옵니다. 파일에 들어 있는 텍스처는 파일 옆(또는 캐시 폴더)에 추출됩니다.',
        'VRM はメートル単位なので、センチメートル (x100) × スケールで読み込みます。ファイル内のテクスチャはファイルの隣 (またはキャッシュフォルダー) に書き出されます。',
        'VRM 以米为单位，导入时换算为厘米 (x100) × 缩放。文件内嵌的贴图会提取到文件旁边（或缓存文件夹）。'),
    'VRM / glTF file: imported with the built-in VRM engine (mesh, skin, blendShapes, expressions, MToon materials, humanoid labels).': (
        'VRM / glTF 파일: 내장 VRM 엔진으로 가져옵니다 (메시, 스킨, blendShape, 표정, MToon 재질, 휴머노이드 라벨).',
        'VRM / glTF ファイル: 内蔵 VRM エンジンで読み込みます (メッシュ、スキン、blendShape、表情、MToon マテリアル、ヒューマノイドラベル)。',
        'VRM / glTF 文件：使用内置 VRM 引擎导入（网格、蒙皮、blendShape、表情、MToon 材质、人形标签）。'),
    '{name}\nFormat {format}  ·  Vertices {vertices:,}  ·  Faces {faces:,}\nMaterials {materials}  ·  Textures {textures}  ·  Joints {bones}  ·  Humanoid bones {humanoid}\nMorphs {morphs}  ·  Expressions {expressions}  ·  Spring bones {springs}': (
        '{name}\n형식 {format}  ·  정점 {vertices:,}  ·  면 {faces:,}\n재질 {materials}  ·  텍스처 {textures}  ·  조인트 {bones}  ·  휴머노이드 본 {humanoid}\n모프 {morphs}  ·  표정 {expressions}  ·  스프링 본 {springs}',
        '{name}\n形式 {format}  ·  頂点 {vertices:,}  ·  面 {faces:,}\nマテリアル {materials}  ·  テクスチャ {textures}  ·  ジョイント {bones}  ·  ヒューマノイドボーン {humanoid}\nモーフ {morphs}  ·  表情 {expressions}  ·  スプリングボーン {springs}',
        '{name}\n格式 {format}  ·  顶点 {vertices:,}  ·  面 {faces:,}\n材质 {materials}  ·  贴图 {textures}  ·  关节 {bones}  ·  人形骨骼 {humanoid}\n变形 {morphs}  ·  表情 {expressions}  ·  弹簧骨骼 {springs}'),
    'Author: {}': (
        '제작자: {}',
        '作者: {}',
        '作者：{}'),
    'Reading VRM…': (
        'VRM 읽는 중…',
        'VRM を読み込み中…',
        '正在读取 VRM…'),
    'Preparing VRM for rigging…': (
        '리깅용으로 VRM 정리 중…',
        'リギング用に VRM を準備中…',
        '正在为绑定准备 VRM…'),
    'VRM import done in {:.1f} s · {} bones renamed to standard names · {} warnings': (
        'VRM 가져오기 완료 ({:.1f}초) · 표준 이름으로 바꾼 본 {}개 · 경고 {}개',
        'VRM 読み込み完了 ({:.1f} 秒) · 標準名に変更したボーン {} 本 · 警告 {} 件',
        'VRM 导入完成（{:.1f} 秒）· 重命名为标准名称的骨骼 {} 个 · 警告 {} 条'),
    'VRM scale': (
        'VRM 배율',
        'VRM スケール',
        'VRM 缩放'),
    '1.0 = real size (VRM meters become Maya centimeters). The MMD Scale above is not used for VRM.': (
        '1.0 = 실제 크기 (VRM의 미터가 Maya 센티미터가 됨). 위의 MMD 배율은 VRM에 쓰이지 않습니다.',
        '1.0 = 実寸 (VRM のメートルが Maya のセンチメートルになります)。上の MMD スケールは VRM には使われません。',
        '1.0 = 实际尺寸（VRM 的米变为 Maya 厘米）。上方的 MMD 缩放不用于 VRM。'),
    'Menu hidden · press Tab to show it again': (
        '메뉴 숨김 · Tab 키를 누르면 다시 나타납니다',
        'メニューを非表示にしました · Tab キーで再表示',
        '菜单已隐藏 · 按 Tab 键重新显示'),
    'Menu shown · press Tab to hide it': (
        '메뉴 표시 · Tab 키를 누르면 숨겨집니다',
        'メニューを表示しました · Tab キーで非表示',
        '菜单已显示 · 按 Tab 键隐藏'),
    'Reset to defaults': (
        '기본값으로 초기화',
        '初期値に戻す',
        '恢复默认值'),
    'Puts the options on this page back to their defaults. The scene and the rig are not changed. Ctrl+Z brings your values back.': (
        '이 페이지의 옵션을 기본값으로 되돌립니다. 씬과 리그는 바뀌지 않습니다. Ctrl+Z로 원래 값을 되살릴 수 있습니다.',
        'このページのオプションを初期値に戻します。シーンとリグは変わりません。Ctrl+Z で元の値に戻せます。',
        '将此页面的选项恢复为默认值。场景和绑定不会改变。按 Ctrl+Z 可找回原来的值。'),
    'The captured chain, colliders and wind arrow stay. A running preview follows.': (
        '지정한 체인, 충돌체, 바람 화살표는 그대로 둡니다. 켜져 있는 미리보기에는 바로 반영됩니다.',
        '指定したチェーン、コライダー、風の矢印はそのまま残ります。実行中のプレビューにはすぐ反映されます。',
        '已指定的链、碰撞体和风向箭头保持不变。正在运行的预览会立即更新。'),
    'Puts the button opacity, guides and zoom back to their defaults. Your picker buttons are not changed.': (
        '버튼 불투명도, 가이드 표시, 확대 비율을 기본값으로 되돌립니다. 만든 피커 버튼은 바뀌지 않습니다.',
        'ボタンの不透明度、ガイド表示、ズームを初期値に戻します。作成したピッカーボタンは変わりません。',
        '将按钮不透明度、参考线和缩放恢复为默认值。您的拾取器按钮不会改变。'),
    '{}: options are back to their defaults · Ctrl+Z to undo': (
        '{}: 옵션을 기본값으로 되돌렸습니다 · Ctrl+Z로 취소',
        '{}: オプションを初期値に戻しました · Ctrl+Z で取り消し',
        '{}：选项已恢复为默认值 · Ctrl+Z 撤销'),
    'Save Advanced Skeleton NameMatcher preset (1-click)': (
        'Advanced Skeleton NameMatcher 프리셋 원클릭 저장',
        'Advanced Skeleton NameMatcher プリセットをワンクリック保存',
        '一键保存 Advanced Skeleton NameMatcher 预设'),
    'Automatically finds Advanced Skeleton on this Maya and saves MMD_AdvancedSkeleton.txt into its NameMatcher preset folder.': (
        '현재 Maya에서 Advanced Skeleton 설치 경로를 자동으로 찾아 NameMatcher 프리셋 폴더에 MMD_AdvancedSkeleton.txt를 저장합니다.',
        'この Maya の Advanced Skeleton インストール先を自動検出し、NameMatcher プリセットフォルダーに MMD_AdvancedSkeleton.txt を保存します。',
        '自动检测当前 Maya 中的 Advanced Skeleton 安装路径，并将 MMD_AdvancedSkeleton.txt 保存到其 NameMatcher 预设文件夹。'),
    'AS folder…': (
        'AS 폴더 지정…',
        'AS フォルダー…',
        'AS 文件夹…'),
    'Manually select your Advanced Skeleton or NameMatcher folder (remembered for 1-click saves).': (
        'Advanced Skeleton 또는 NameMatcher 폴더를 직접 지정합니다 (한 번 지정하면 다음부터 원클릭 저장에 기억됩니다).',
        'Advanced Skeleton または NameMatcher フォルダーを手動で指定します（記憶され、次回からワンクリック保存できます）。',
        '手动选择 Advanced Skeleton 或 NameMatcher 文件夹（会记住路径，之后可一键保存）。'),
    'Select Advanced Skeleton or NameMatcher folder': (
        'Advanced Skeleton 또는 NameMatcher 폴더 선택',
        'Advanced Skeleton または NameMatcher フォルダーを選択',
        '选择 Advanced Skeleton 或 NameMatcher 文件夹'),
    'Advanced Skeleton folder not found · cancelled.': (
        'Advanced Skeleton 폴더를 찾지 못해 취소되었습니다.',
        'Advanced Skeleton フォルダーが見つからずキャンセルされました。',
        '未找到 Advanced Skeleton 文件夹，已取消。'),
    'Saved Advanced Skeleton NameMatcher preset: {}': (
        'Advanced Skeleton NameMatcher 프리셋 저장 완료: {}',
        'Advanced Skeleton NameMatcher プリセットを保存しました: {}',
        '已保存 Advanced Skeleton NameMatcher 预设：{}'),
    'Saved {} to {} Advanced Skeleton NameMatcher folders ({})': (
        '{} 프리셋을 Advanced Skeleton NameMatcher 폴더 {}곳에 저장했습니다 ({})',
        '{} を {} か所の Advanced Skeleton NameMatcher フォルダーに保存しました ({})',
        '已将 {} 保存到 {} 个 Advanced Skeleton NameMatcher 文件夹（{}）'),
    # KALLOS Beta v0.0.2 additions (Advanced Skeleton Bridge · FootRoll fix · Neck & Head)
    'Spine · Neck & Head': (
        '척추 · 목 · 머리',
        '背骨・首・頭',
        '脊柱 · 颈部与头部'),
    'Waist-to-chest rig plus Neck (circle) and Head (cube) controls.': (
        '허리~가슴 리그와 목(원), 머리(큐브) 컨트롤러를 자동으로 구축합니다.',
        '腰〜胸のリグに加え、首（円）と頭（キューブ）コントロールを作成します。',
        '自动构建腰部到胸部绑定，以及颈部（圆形）与头部（立方体）控制器。'),
    'Build a complete biped rig (including circle Neck and cube Head) from guide or standard skeletons.': (
        '가이드 또는 표준 스켈레톤에서 전체 바이페드 리그(원형 목·큐브 머리 포함)를 한 번에 구축합니다.',
        'ガイドまたは標準スケルトンからバイペッドリグ一式（円形の首・キューブの頭を含む）を構築します。',
        '从引导或标准骨骼一键构建完整两足绑定（包含圆形颈部与立方体头部）。'),
    'Rig spine, neck & head': (
        '척추 · 목 · 머리 리깅',
        '背骨・首・頭をリギング',
        '绑定脊柱、颈部与头部'),
    'Press Detect waist, spine & head, then Build (Neck = circle, Head = cube).': (
        "'허리·척추·머리 감지'를 누른 뒤 빌드하세요 (목 = 원, 머리 = 큐브).",
        '「腰・背骨・頭を検出」を押してからビルドします（首＝円、頭＝キューブ）。',
        '点击“检测腰部、脊柱与头部”后构建（颈部=圆形，头部=立方体）。'),
    'Removes unskinned duplicate leg/IK bones, merges arm/wrist sub-twists (Part2–4 → Part1) and removes conflicting expressions. Bones with skin weights are always protected.': (
        '웨이트가 없는 중복 다리/IK 본을 정리하고, 팔·손목 다중 트위스트(Part2–4 → Part1) 웨이트를 병합하며 충돌 Expression을 제거합니다. 스킨 웨이트가 있는 본은 항상 보호됩니다.',
        'ウェイトのない重複脚/IK ボーンを整理し、腕・手首の複数ツイスト (Part2–4 → Part1) を統合して競合エクスプレッションを削除します。スキンウェイトがあるボーンは常に保護されます。',
        '清理无权重的重复腿/IK 骨骼、合并手臂/手腕多段扭转骨（Part2–4 → Part1）并删除冲突表达式。有蒙皮权重的骨骼始终受保护。'),
    'Merge arm/wrist multi-twist sub-bones (ElbowPart2–4 → ElbowPart1)': (
        '팔·손목 다중 트위스트 본 병합 (ElbowPart2–4 → ElbowPart1)',
        '腕・手首の複数ツイストボーンを統合 (ElbowPart2–4 → ElbowPart1)',
        '合并手臂/手腕多段扭转骨（ElbowPart2–4 → ElbowPart1）'),
    'Prevents frozen sub-twist bones next to the wrist when expressions are removed or when using Advanced Skeleton.': (
        'Expression 삭제 후나 Advanced Skeleton 빌드 시 손목 옆 트위스트 서브본이 굳어 메쉬가 찌그러지는 현상을 막아줍니다.',
        'エクスプレッション削除後や Advanced Skeleton ビルド時に手首横のサブツイストが固定されて潰れるのを防ぎます。',
        '防止删除表达式后或使用 Advanced Skeleton 构建时手腕旁的辅助扭转骨冻结导致网格塌陷。'),
    'Finds unskinned duplicate bones, multi-twist sub-bones and conflicting expressions.': (
        '웨이트 없는 중복 본, 팔·손목 다중 트위스트 본, 충돌 Expression을 자동으로 찾습니다.',
        'ウェイトのない重複ボーン、複数ツイストボーン、競合エクスプレッションを検出します。',
        '自动查找无权重重复骨骼、多段扭转骨及冲突表达式。'),
    'Copies core bones, rotations, skin weights and expressions with a safe-cleanup prompt.': (
        '코어 본, 현재 회전값, 스킨 웨이트, Expression 목록과 안전 정리용 AI 프롬프트를 복사합니다.',
        'コアボーン、回転値、スキンウェイト、エクスプレッションと安全な整理用 AI プロンプトをコピーします。',
        '复制核心骨骼、当前旋转、蒙皮权重、表达式以及安全清理 AI 提示词。'),
    '3. Advanced Skeleton Bridge (1-click prep & wrist fix)': (
        '3. Advanced Skeleton 브리지 (원클릭 준비 · 손목 보정)',
        '3. Advanced Skeleton ブリッジ（ワンクリック準備・手首補正）',
        '3. Advanced Skeleton 桥接（一键准备与手腕修复）'),
    'Prepares PMX / VRM skeletons cleanly for Advanced Skeleton 5/6 so the wrist never twists or collapses.': (
        'PMX / VRM 스켈레톤을 Advanced Skeleton 5/6에 완벽히 맞게 정리해 손목 찌그러짐과 비틀림을 방지합니다.',
        'PMX / VRM スケルトンを Advanced Skeleton 5/6 用に整え、手首のねじれや潰れを防ぎます。',
        '将 PMX / VRM 骨骼完整适配至 Advanced Skeleton 5/6，避免手腕扭曲或塌陷。'),
    'Merge arm/wrist sub-twists (Part2–4 → Part1)': (
        '팔·손목 서브 트위스트 병합 (Part2–4 → Part1)',
        '腕・手首サブツイスト統合 (Part2–4 → Part1)',
        '合并手臂/手腕辅助扭转骨（Part2–4 → Part1）'),
    'Transfers forearm/upperarm sub-twist weights cleanly to Part1 with 0% weight loss.': (
        '전완·상완 다중 트위스트 본(手捩1~3 등)의 스킨 웨이트를 0% 손실로 Part1에 깔끔하게 병합합니다.',
        '前腕・上腕の複数ツイストウェイトを 0% ロスで Part1 へ統合します。',
        '将前臂/上臂多段扭转骨权重零损失合并到 Part1。'),
    'Dual Quaternion skinning (replaces PMX SDEF)': (
        'Dual Quaternion 스키닝 적용 (PMX SDEF 대체)',
        'Dual Quaternion スキニング適用（PMX SDEF 代替）',
        '启用双四元数蒙皮（替代 PMX SDEF）'),
    'Prevents candy-wrapper volume collapse at the wrist.': (
        '손목을 비틀 때 사탕 껍질처럼 볼륨이 찌그러지는 현상을 막아줍니다.',
        '手首をひねったときのキャンディラッパー状の潰れを防ぎます。',
        '防止手腕扭转时出现糖纸状体积塌陷。'),
    '1-Click Prepare for Advanced Skeleton': (
        'Advanced Skeleton 원클릭 완벽 준비',
        'Advanced Skeleton ワンクリック準備',
        '一键适配 Advanced Skeleton'),
    'Renames to NameMatcher:, cleans D-bones & expressions, merges wrist sub-twists, fixes bind rotates, sets Dual Quaternion, and updates MMD_AdvancedSkeleton.txt.': (
        'NameMatcher: 리네임, D본·Expression 제거, 손목 서브 트위스트 병합, 바인드 회전 정리, Dual Quaternion 전환, 씬 맞춤형 MMD_AdvancedSkeleton.txt 저장까지 한 번에 처리합니다.',
        'NameMatcher: リネーム、Dボーン・式削除、手首サブツイスト統合、バインド回転整理、Dual Quaternion 化、シーンに合わせた MMD_AdvancedSkeleton.txt 保存を一括で行います。',
        '一次性完成 NameMatcher: 重命名、D骨与表达式清理、手腕扭转骨合并、绑定旋转清理、双四元数切换及动态 MMD_AdvancedSkeleton.txt 保存。'),
    'Check / fix AS FitSkeleton (before Build)': (
        'AS FitSkeleton 검수·보정 (Build 전)',
        'AS FitSkeleton 検査・補正（Build 前）',
        '检查/修复 AS FitSkeleton（Build 前）'),
    'Run after snapping FitSkeleton via NameMatcher and before clicking Build AdvancedSkeleton. Fixes straight elbows, wrist roll, and twistJoints.': (
        'NameMatcher로 FitSkeleton을 스냅한 직후, Build AdvancedSkeleton을 누르기 전에 실행하세요. 일직선/역꺾임 팔꿈치, 손목 회전 오차, twistJoints 개수를 보정합니다.',
        'NameMatcher で FitSkeleton をスナップした後、Build 前に実行します。直線・逆反りの肘、手首回転誤差、twistJoints 数を補正します。',
        '在 NameMatcher 对齐 FitSkeleton 之后、点击 Build 之前运行。修复笔直/反折手肘、手腕旋转误差并同步 twistJoints。'),
    'Repair built AS wrist (after Build)': (
        '빌드된 AS 손목 복구 (Build 후)',
        'ビルド済み AS 手首修復（Build 後）',
        '修复已构建 AS 手腕（Build 后）'),
    'Fixes wrist twisting/squashing on an already-built Advanced Skeleton rig (Quaternion constraints, frozen ElbowPart1, double-translate, Dual Quaternion).': (
        '이미 빌드된 Advanced Skeleton 리그의 손목 찌그러짐을 복구합니다 (쿼터니언 컨스트레인, 끊긴 ElbowPart1 연결, 이중 이동 해제, Dual Quaternion).',
        'ビルド済み Advanced Skeleton リグの手首の潰れ・ねじれを修復します（クォータニオン化、未接続 ElbowPart1 接続、二重移動解除、Dual Quaternion）。',
        '修复已构建 Advanced Skeleton 绑定的手腕扭曲/塌陷（四元数约束、连接未驱动的 ElbowPart1、解除双重位移、双四元数蒙皮）。'),
    'Advanced Skeleton prep & check report appears here.': (
        'Advanced Skeleton 준비 및 검수 결과가 여기에 표시됩니다.',
        'Advanced Skeleton の準備・検査結果がここに表示されます。',
        'Advanced Skeleton 准备与检查报告将显示在此处。'),
    'AS ready · renamed {} · deleted {} bones / {} exprs · DQ skins {} · Elbow twists {}': (
        'AS 준비 완료 · 리네임 {} · 삭제 본 {}/식 {} · DQ 스킨 {} · 전완 트위스트 {}',
        'AS 準備完了 · リネーム {} · 削除ボーン {}/式 {} · DQ スキン {} · 前腕ツイスト {}',
        'AS 已就绪 · 重命名 {} · 删除骨骼 {}/表达式 {} · DQ 蒙皮 {} · 前臂扭转骨 {}'),
    'FitSkeleton checked · elbows {} · wrists {} · twists {}': (
        'FitSkeleton 검수 완료 · 팔꿈치 보정 {} · 손목 정리 {} · 트위스트 동기화 {}',
        'FitSkeleton 検査完了 · 肘補正 {} · 手首整理 {} · ツイスト同期 {}',
        'FitSkeleton 检查完成 · 修复手肘 {} · 清理手腕 {} · 同步扭转 {}'),
    'Built AS wrist repaired · exprs {} · quat {} · twists {} · double-T {} · DQ {}': (
        'AS 손목 복구 완료 · 식 {} · 쿼터니언 {} · 트위스트 연결 {} · 이중이동 해제 {} · DQ {}',
        'AS 手首修復完了 · 式 {} · クォータニオン {} · ツイスト接続 {} · 二重移動解除 {} · DQ {}',
        '已修复 AS 手腕 · 表达式 {} · 四元数 {} · 连接扭转 {} · 解除双位移 {} · DQ {}'),
    'No character joints found in the scene.': (
        '씬에서 캐릭터 조인트를 찾지 못했습니다.',
        'シーン内にキャラクターのジョイントが見つかりません。',
        '场景中未找到角色骨骼。'),
    'Renamed / isolated joints: {}': (
        '리네임 / 네임스페이스 분리 조인트: {}',
        'リネーム / 名前空間分離ジョイント: {}',
        '重命名 / 命名空间隔离骨骼：{}'),
    'Deleted unskinned/duplicate bones: {} · expressions: {} · weight transfers: {}': (
        '삭제한 중복/비웨이트 본: {} · 삭제 Expression: {} · 웨이트 병합: {}',
        '削除した重複/非ウェイトボーン: {} · 削除式: {} · ウェイト転送: {}',
        '已删除重复/无权重骨骼：{} · 表达式：{} · 权重转移：{}'),
    'Bind-safe rotate cleanups: {} · Dual Quaternion skins: {} · ScaleCompensate fixed: {}': (
        '바인드 안전 회전 정리: {} · Dual Quaternion 스킨: {} · ScaleCompensate 복구: {}',
        'バインド安全回転整理: {} · Dual Quaternion スキン: {} · ScaleCompensate 修正: {}',
        '绑定安全旋转清理：{} · 双四元数蒙皮：{} · ScaleCompensate 修复：{}'),
    'Detected twist joints -> Shoulder: {} · Elbow/Forearm: {}': (
        '감지된 트위스트 본 → 상완(Shoulder): {} · 전완(Elbow): {}',
        '検出されたツイストボーン → 上腕(Shoulder): {} · 前腕(Elbow): {}',
        '检测到的扭转骨 → 上臂(Shoulder)：{} · 前臂(Elbow)：{}'),
    'NameMatcher preset updated: {}': (
        'NameMatcher 프리셋 업데이트 완료: {}',
        'NameMatcher プリセット更新完了: {}',
        'NameMatcher 预设已更新：{}'),
    'NameMatcher preset not auto-saved (select AS folder manually if needed).': (
        'NameMatcher 프리셋 자동 저장 안 됨 (필요하면 AS 폴더를 수동 지정하세요).',
        'NameMatcher プリセットは自動保存されませんでした（必要なら AS フォルダーを手動指定してください）。',
        '未自动保存 NameMatcher 预设（如有需要请手动选择 AS 文件夹）。'),
    "Next in Advanced Skeleton: NameMatcher -> snap FitSkeleton -> click 'Check / fix FitSkeleton' here -> Build AdvancedSkeleton.": (
        "다음 단계: Advanced Skeleton에서 NameMatcher로 FitSkeleton 스냅 → 여기서 'AS FitSkeleton 검수·보정' 클릭 → Build AdvancedSkeleton 실행.",
        '次の手順: Advanced Skeleton の NameMatcher で FitSkeleton をスナップ → ここで「AS FitSkeleton 検査・補正」を実行 → Build AdvancedSkeleton。',
        '下一步：在 Advanced Skeleton 中用 NameMatcher 对齐 FitSkeleton → 点击此处的“检查/修复 AS FitSkeleton” → Build AdvancedSkeleton。'),
    "No 'FitSkeleton' found. Snap the Advanced Skeleton FitSkeleton via NameMatcher first.": (
        "'FitSkeleton'을 찾지 못했습니다. 먼저 Advanced Skeleton의 NameMatcher로 FitSkeleton을 불러와 스냅하세요.",
        "'FitSkeleton' が見つかりません。先に Advanced Skeleton の NameMatcher で FitSkeleton をスナップしてください。",
        "未找到 'FitSkeleton'。请先在 Advanced Skeleton 的 NameMatcher 中对齐 FitSkeleton。"),
    'Fixed elbow bend: {}': (
        '팔꿈치 굽힘 보정: {}',
        '肘の曲げ角度を補正: {}',
        '已修复手肘弯曲：{}'),
    'Elbow bend OK (clean backward bend).': (
        '팔꿈치 굽힘 정상 (뒤쪽 굽힘 확인됨).',
        '肘の曲げ角度は正常です（後方への曲がりを確認）。',
        '手肘弯曲正常（已向后微弯）。'),
    'Cleaned FitSkeleton wrist rotate: {}': (
        'FitSkeleton 손목 회전 정리: {}',
        'FitSkeleton 手首の回転を整理: {}',
        '已清理 FitSkeleton 手腕旋转：{}'),
    'FitSkeleton wrist transforms clean.': (
        'FitSkeleton 손목 트랜스폼 정상.',
        'FitSkeleton 手首のトランスフォームは正常です。',
        'FitSkeleton 手腕变换正常。'),
    'Synced FitSkeleton twistJoints: {}': (
        'FitSkeleton twistJoints 동기화: {}',
        'FitSkeleton twistJoints を同期: {}',
        '已同步 FitSkeleton twistJoints：{}'),
    'FitSkeleton {} has no twistJoints attr yet — in AS Body > Edit, set twistJoints = {} if needed.': (
        'FitSkeleton {}에 twistJoints 속성이 아직 없습니다 — 필요하면 AS Body > Edit에서 twistJoints = {}로 설정하세요.',
        'FitSkeleton {} に twistJoints 属性がありません — 必要なら AS Body > Edit で twistJoints = {} を設定してください。',
        'FitSkeleton {} 尚无 twistJoints 属性 — 如有需要请在 AS Body > Edit 中设置 twistJoints = {}。'),
    'Character twist bones -> Shoulder: {} · Elbow: {}': (
        '캐릭터 트위스트 본 → 상완(Shoulder): {} · 전완(Elbow): {}',
        'キャラクターのツイストボーン → 上腕(Shoulder): {} · 前腕(Elbow): {}',
        '角色扭转骨 → 上臂(Shoulder)：{} · 前臂(Elbow)：{}'),
    'Deleted leftover MMD expressions: {} · bind-safe resets: {}': (
        '남아 있던 MMD Expression 삭제: {} · 바인드 안전 리셋: {}',
        '残存 MMD エクスプレッション削除: {} · バインド安全リセット: {}',
        '已删除残留 MMD 表达式：{} · 绑定安全重置：{}'),
    'Upgraded constraints to Shortest Quaternion: {}': (
        'Shortest Quaternion으로 업그레이드한 컨스트레인: {}',
        'Shortest Quaternion に更新したコンストレイント: {}',
        '已升级为最短路径四元数的约束：{}'),
    'Connected un-driven twist joints: {}': (
        '끊겨 있던 트위스트 본 자동 연결: {}',
        '未接続のツイストボーンを自動接続: {}',
        '已自动连接未驱动的扭转骨：{}'),
    'Removed ElbowPart1->Wrist double-translate: {}': (
        'ElbowPart1→Wrist 이중 이동 충돌 해제: {}',
        'ElbowPart1→Wrist の二重移動競合を解除: {}',
        '已解除 ElbowPart1→Wrist 双重位移冲突：{}'),
    'Dual Quaternion skins: {} · ScaleCompensate fixed: {}': (
        'Dual Quaternion 전환 스킨: {} · ScaleCompensate 복구: {}',
        'Dual Quaternion 変換スキン: {} · ScaleCompensate 修正: {}',
        '双四元数蒙皮：{} · ScaleCompensate 修复：{}'),
    ' · consolidated {} arm/wrist twist sub-bones': (
        ' · 팔·손목 서브 트위스트 {}개 병합',
        ' · 腕・手首サブツイスト {} 個を統合',
        ' · 已合并 {} 个手臂/手腕辅助扭转骨'),
    'Delete only conflicting MMD twist / helper / eye expressions + bind-safe rotate reset (no bones deleted)': (
        '충돌하는 MMD 트위스트 / 보조 / 눈 Expression만 삭제하고 바인드 안전 회전 리셋 (본 삭제 없음)',
        '競合する MMD ツイスト / 補助 / 目エクスプレッションのみ削除し、バインド安全に回転リセット（ボーン削除なし）',
        '仅删除冲突的 MMD 扭转/辅助/眼部表达式并执行绑定安全旋转重置（不删除骨骼）'),
    'Finds waist, spine, chest, neck and head automatically on any skeleton. Builds Spine FK/IK plus Neck (circle) and Head (cube) controls with Follow switches.': (
        '어떤 스켈레톤에서도 허리·척추·가슴·목·머리를 자동으로 감지해 척추 FK/IK와 목(원), 머리(큐브) 컨트롤러를 함께 구축합니다.',
        'あらゆるスケルトンから腰・背骨・胸・首・頭を自動検出し、背骨 FK/IK と首（円）・頭（キューブ）コントロールを構築します。',
        '自动检测任意骨骼的腰部、脊柱、胸部、颈部和头部，构建脊柱 FK/IK 以及带跟随开关的颈部（圆形）与头部（立方体）控制器。'),
    'Detect waist, spine & head': (
        '허리 · 척추 · 목 · 머리 감지',
        '腰・背骨・首・頭を検出',
        '检测腰部、脊柱、颈部与头部'),
    'Neck joint (首 / Neck · circle control)': (
        '목 조인트 (首 / Neck · 원형 컨트롤러)',
        '首ジョイント（首 / Neck · 円形コントロール）',
        '颈部骨骼（首 / Neck · 圆形控制器）'),
    'Head': (
        '머리',
        '頭',
        '头部'),
    'Head joint (頭 / Head · cube control)': (
        '머리 조인트 (頭 / Head · 큐브 컨트롤러)',
        '頭ジョイント（頭 / Head · キューブコントロール）',
        '头部骨骼（頭 / Head · 立方体控制器）'),
    'Head: {}': (
        '머리: {}',
        '頭: {}',
        '头部：{}'),
    'none': (
        '없음',
        'なし',
        '无'),
    'Neck (circle) & Head (cube)': (
        '목(원) & 머리(큐브) 포함',
        '首（円）& 頭（キューブ）を含む',
        '包含颈部（圆）与头部（立方体）'),
    'Builds a circle control on Neck and a cube control on Head, following Chest cleanly in both FK and IK.': (
        '목에는 원형 컨트롤러, 머리에는 큐브 컨트롤러를 만들며 FK/IK 어느 모드에서도 가슴을 자연스럽게 따라갑니다.',
        '首に円形コントロール、頭にキューブコントロールを作成し、FK/IK どちらでも胸に追従します。',
        '在颈部创建圆形控制器、在头部创建立方体控制器，在 FK 和 IK 模式下均平滑跟随胸部。'),
    'Build spine, neck & head': (
        '척추 · 목 · 머리 빌드',
        '背骨・首・頭をビルド',
        '构建脊柱、颈部与头部'),
    'Neck & head only': (
        '목 · 머리만 빌드',
        '首・頭のみビルド',
        '仅构建颈部与头部'),
    'Builds only the Neck (circle) and Head (cube) controls without rebuilding the spine.': (
        '척추를 다시 만들지 않고 목(원)과 머리(큐브) 컨트롤러만 단독으로 생성합니다.',
        '背骨を再構築せず、首（円）と頭（キューブ）コントロールのみ単独で作成します。',
        '不重建脊柱，仅单独创建颈部（圆形）与头部（立方体）控制器。'),
    'Spine detected: {} → {} ({} joints){}': (
        '척추 감지 완료: {} → {} ({}개 조인트){}',
        '背骨を検出: {} → {}（{} ジョイント）{}',
        '已检测到脊柱：{} → {}（{} 个骨骼）{}'),
    'Neck (circle)': (
        '목(원)',
        '首(円)',
        '颈部(圆)'),
    'Head (cube)': (
        '머리(큐브)',
        '頭(キューブ)',
        '头部(立方体)'),
    "Built '{}' · {} spine joints · {} · {}{}": (
        "'{}' 빌드 완료 · 척추 {}개 · {} · {}{}",
        "'{}' をビルド · 背骨 {} 本 · {} · {}{}",
        "已构建 '{}' · {} 个脊柱骨骼 · {} · {}{}"),
    "Built '{}': {}": (
        "'{}' 빌드 완료: {}",
        "'{}' をビルド: {}",
        "已构建 '{}'：{}"),
    'No Neck or Head joint found. Pick Neck / Head manually or run Detect first.': (
        '목 또는 머리 조인트를 찾지 못했습니다. 먼저 감지를 실행하거나 직접 지정하세요.',
        '首または頭のジョイントが見つかりません。先に検出を実行するか手動で指定してください。',
        '未找到颈部或头部骨骼。请先运行检测或手动选择。'),
    'Scanning scene bones & expressions…': (
        '씬의 본과 Expression 스캔 중…',
        'シーンのボーンと Expression をスキャン中…',
        '正在扫描场景骨骼和 Expression…'),
    'Building AI prompt…': (
        'AI 프롬프트 생성 중…',
        'AI プロンプトを生成中…',
        '正在生成 AI 提示词…'),
    'Prompt ready': (
        '프롬프트 준비 완료',
        'プロンプトの準備完了',
        '提示词已就绪'),
    '1/6 Scanning scene bones & skin weights…': (
        '1/6 씬 본과 스킨 웨이트 스캔 중…',
        '1/6 シーンのボーンとスキンウェイトをスキャン中…',
        '1/6 正在扫描场景骨骼与蒙皮权重…'),
    '2/6 Renaming bones & isolating namespace…': (
        '2/6 본 이름 변경 및 네임스페이스 분리 중…',
        '2/6 ボーン名変更とネームスペース分離中…',
        '2/6 正在重命名骨骼并隔离命名空间…'),
    '3/6 Cleaning D-bones, expressions & wrist sub-twists…': (
        '3/6 D-본, Expression 및 손목 서브 트위스트 정리 중…',
        '3/6 D ボーン・Expression・手首サブツイストを整理中…',
        '3/6 正在清理 D 骨、Expression 与手腕辅助扭转骨…'),
    '4/6 Fixing bind rotations & scale compensation…': (
        '4/6 바인드 회전 및 스케일 보정 복구 중…',
        '4/6 バインド回転とスケール補正を修復中…',
        '4/6 正在修复绑定旋转与缩放补偿…'),
    '5/6 Applying Dual Quaternion skinning…': (
        '5/6 Dual Quaternion 스키닝 적용 중…',
        '5/6 Dual Quaternion スキニングを適用中…',
        '5/6 正在应用双四元数蒙皮…'),
    '6/6 Saving dynamic NameMatcher preset…': (
        '6/6 동적 NameMatcher 프리셋 저장 중…',
        '6/6 動的 NameMatcher プリセットを保存中…',
        '6/6 正在保存动态 NameMatcher 预设…'),
    'Done': (
        '완료',
        '完了',
        '完成'),
    'Inspecting FitSkeleton…': (
        'FitSkeleton 검사 중…',
        'FitSkeleton を検査中…',
        '正在检查 FitSkeleton…'),
    'Checking elbow bend, wrist orient & twistJoints…': (
        '팔꿈치 굽힘, 손목 방향 및 twistJoints 확인 중…',
        '肘の曲げ・手首の向き・twistJoints を確認中…',
        '正在检查肘部弯曲、手腕朝向和 twistJoints…'),
    'Scanning character joints & constraints…': (
        '캐릭터 조인트 및 컨스트레인트 스캔 중…',
        'キャラクタージョイントとコンストレイントをスキャン中…',
        '正在扫描角色骨骼与约束…'),
    'Cleaning leftover MMD expressions…': (
        '남아있는 MMD Expression 정리 중…',
        '残存する MMD Expression を整理中…',
        '正在清理残留的 MMD Expression…'),
    'Upgrading arm/wrist constraints & twist drivers…': (
        '팔·손목 컨스트레인트 및 트위스트 드라이버 업그레이드 중…',
        '腕・手首コンストレイントとツイストドライバーを更新中…',
        '正在升级手臂/手腕约束与扭转驱动…'),
    'Updating skinning & scale compensation…': (
        '스키닝 및 스케일 보정 갱신 중…',
        'スキニングとスケール補正を更新中…',
        '正在更新蒙皮与缩放补偿…'),
    'Paste the AI JSON answer first.': (
        '먼저 AI의 JSON 답변을 붙여 넣으세요.',
        '先に AI の JSON 回答を貼り付けてください。',
        '请先粘贴 AI 返回的 JSON。'),
    'JSON must be an object.': (
        'JSON은 객체 형식이어야 합니다.',
        'JSON はオブジェクト形式である必要があります。',
        'JSON 必须是对象格式。'),
    'All 17 required Advanced Skeleton core bones verified.': (
        'Advanced Skeleton 필수 코어 본 17종 모두 확인되었습니다.',
        'Advanced Skeleton 必須コアボーン 17 種すべてを確認しました。',
        '已验证全部 17 个 Advanced Skeleton 必需核心骨骼。'),
    '⚠ Unmapped AS core bones ({}): {} — copy the AI AS Prep prompt below to map custom bone names.': (
        '⚠ 매핑되지 않은 AS 코어 본 ({}개): {} — 아래 AI AS 준비 프롬프트를 복사해 커스텀 본 이름을 매핑하세요.',
        '⚠ 未マッピングの AS コアボーン ({}個): {} — 下の AI AS 準備プロンプトでカスタムボーン名をマッピングしてください。',
        '⚠ 未映射的 AS 核心骨骼（{}个）：{} — 请复制下方 AI AS 准备提示词以映射自定义骨骼名。'),
    'Listing scene joints…': (
        '씬 조인트 목록 수집 중…',
        'シーンジョイント一覧を取得中…',
        '正在列出场景骨骼…'),
    'Scanned {} joints': (
        '조인트 {}개 스캔 완료',
        'ジョイント {} 個のスキャン完了',
        '已扫描 {} 个骨骼'),
    'Reading skin weights ({}/{}): {}': (
        '스킨 웨이트 읽는 중 ({}/{}): {}',
        'スキンウェイト読み込み中 ({}/{}): {}',
        '正在读取蒙皮权重 ({}/{})：{}'),
    'Reading joints ({}/{})…': (
        '조인트 정보 읽는 중 ({}/{})…',
        'ジョイント情報読み込み中 ({}/{})…',
        '正在读取骨骼信息 ({}/{})…'),
    'Maya is working — this window will close automatically.': (
        'Maya가 작업 중입니다 — 완료되면 이 창은 자동으로 닫힙니다.',
        'Maya が処理中です — 完了するとこのウィンドウは自動で閉じます。',
        'Maya 正在处理中 — 完成后此窗口会自动关闭。'),
    "Not scanned yet · press 'Scan bones'": (
        "아직 스캔 안 함 · '본 스캔' 버튼을 눌러 시작하세요",
        '未スキャン · 「ボーンをスキャン」を押してください',
        '尚未扫描 · 请点击“扫描骨骼”'),
    'Paste AI JSON here ({"rename": {...}, "cleanup": {...}} or {"old": "NameMatcher:Wrist_L"})': (
        'AI JSON을 여기에 붙여 넣으세요 ({"rename": {...}, "cleanup": {...}} 또는 {"old": "NameMatcher:Wrist_L"})',
        'AI JSON をここに貼り付け ({"rename": {...}, "cleanup": {...}} または {"old": "NameMatcher:Wrist_L"})',
        '在此粘贴 AI JSON（{"rename": {...}, "cleanup": {...}} 或 {"old": "NameMatcher:Wrist_L"}）'),
    'Scanning scene bones': (
        '씬 본 스캔 중',
        'シーンボーンをスキャン中',
        '正在扫描场景骨骼'),
    'Inspecting joints and skin weights…': (
        '조인트와 스킨 웨이트를 분석하고 있습니다…',
        'ジョイントとスキンウェイトを解析しています…',
        '正在分析骨骼与蒙皮权重…'),
    'Suggesting bone names': (
        '본 이름 자동 추천 중',
        'ボーン名を自動提案中',
        '正在自动推荐骨骼名称'),
    'Preparing name suggestions…': (
        '이름 추천 목록을 준비하고 있습니다…',
        '名前提案リストを準備しています…',
        '正在准备名称推荐…'),
    'Building AI prompt': (
        'AI 프롬프트 생성 중',
        'AI プロンプトを作成中',
        '正在生成 AI 提示词'),
    'Collecting scene bones…': (
        '씬 본 데이터를 수집하고 있습니다…',
        'シーンボーンのデータを収集しています…',
        '正在收集场景骨骼数据…'),
    'Renaming scene bones': (
        '본 이름 변경 중',
        'ボーン名を変更中',
        '正在重命名场景骨骼'),
    'Applying bone mapping…': (
        '본 이름 매핑을 적용하고 있습니다…',
        'ボーンマッピングを適用しています…',
        '正在应用骨骼映射…'),
    'Restoring original bone names': (
        '원래 본 이름 복원 중',
        '元のボーン名を復元中',
        '正在恢复原始骨骼名'),
    'Restoring saved joint names…': (
        '저장된 원래 조인트 이름으로 되돌리고 있습니다…',
        '保存された元のジョイント名に戻しています…',
        '正在恢复已保存的原始骨骼名…'),
    'Diagnosing duplicate bones & expressions': (
        '중복 본 · Expression 진단 중',
        '重複ボーン・Expression を診断中',
        '正在诊断重复骨骼与 Expression'),
    'Scanning joints, skin weights and expressions…': (
        '조인트, 스킨 웨이트, Expression을 스캔하고 있습니다…',
        'ジョイント・スキンウェイト・Expression をスキャンしています…',
        '正在扫描骨骼、蒙皮权重与 Expression…'),
    'Preparing for Advanced Skeleton': (
        'Advanced Skeleton 준비 중',
        'Advanced Skeleton 準備中',
        '正在准备 Advanced Skeleton'),
    'Scanning skeleton and preparing for Advanced Skeleton…': (
        '스켈레톤을 검사하고 Advanced Skeleton 준비를 진행하고 있습니다…',
        'スケルトンを検査し Advanced Skeleton の準備を進めています…',
        '正在检查骨架并准备 Advanced Skeleton…'),
    'Building AI AS prep prompt': (
        'AI AS 준비 프롬프트 생성 중',
        'AI AS 準備プロンプトを作成中',
        '正在生成 AI AS 准备提示词'),
    'Collecting bones, skin weights and expressions…': (
        '본, 스킨 웨이트, Expression 정보를 수집하고 있습니다…',
        'ボーン・スキンウェイト・Expression 情報を収集しています…',
        '正在收集骨骼、蒙皮权重与 Expression 信息…'),
    'Applying AI JSON & preparing AS': (
        'AI JSON 적용 및 AS 준비 중',
        'AI JSON 適用と AS 準備中',
        '正在应用 AI JSON 并准备 AS'),
    'Parsing AI JSON and preparing for Advanced Skeleton…': (
        'AI JSON을 해석하고 Advanced Skeleton 준비를 실행하고 있습니다…',
        'AI JSON を解析して Advanced Skeleton の準備を実行しています…',
        '正在解析 AI JSON 并执行 Advanced Skeleton 准备…'),
    'Checking & fixing AS FitSkeleton': (
        'AS FitSkeleton 검사 · 수정 중',
        'AS FitSkeleton を検査・修正中',
        '正在检查并修复 AS FitSkeleton'),
    'Checking FitSkeleton elbows, wrists & twist joints…': (
        'FitSkeleton 팔꿈치, 손목 및 트위스트 조인트를 확인하고 있습니다…',
        'FitSkeleton の肘・手首・ツイストジョイントを確認しています…',
        '正在检查 FitSkeleton 的肘部、手腕与扭转骨…'),
    'Repairing built AS wrist': (
        '빌드된 AS 손목 복구 중',
        'ビルド済み AS 手首を修復中',
        '正在修复已构建的 AS 手腕'),
    'Repairing constraints, twists & Dual Quaternion skinning…': (
        '컨스트레인트, 트위스트 및 Dual Quaternion 스키닝을 복구하고 있습니다…',
        'コンストレイント・ツイスト・Dual Quaternion スキニングを修復しています…',
        '正在修复约束、扭转和双四元数蒙皮…'),
    'Building AI cleanup prompt': (
        'AI 정리 프롬프트 생성 중',
        'AI 整理プロンプトを作成中',
        '正在生成 AI 清理提示词'),
    'Running safe cleanup': (
        '안전 정리 실행 중',
        '安全クリーンアップを実行中',
        '正在执行安全清理'),
    'Applying safe cleanup plan…': (
        '안전 정리 계획을 적용하고 있습니다…',
        '安全クリーンアップ計画を適用しています…',
        '正在应用安全清理计划…'),
    'Orienting joints': (
        '조인트 방향 정렬 중',
        'ジョイント方向を整列中',
        '正在定向骨骼'),
    'Updating joint orientations and bind matrices…': (
        '조인트 축과 바인드 매트릭스를 갱신하고 있습니다…',
        'ジョイント軸とバインド行列を更新しています…',
        '正在更新骨骼方向与绑定矩阵…'),
    'Orienting joints to world': (
        '월드 축으로 조인트 정렬 중',
        'ワールド軸にジョイントを整列中',
        '正在将骨骼对齐到世界坐标'),
    'Aligning joint axes to world…': (
        '조인트 축을 월드 방향에 맞추고 있습니다…',
        'ジョイント軸をワールド方向に揃えています…',
        '正在将骨骼轴对齐到世界方向…'),
    'Creating FK controls': (
        'FK 컨트롤러 생성 중',
        'FK コントローラーを作成中',
        '正在创建 FK 控制器'),
    'Building NURBS FK curves & constraints…': (
        'NURBS FK 커브와 컨스트레인트를 생성하고 있습니다…',
        'NURBS FK カーブとコンストレイントを作成しています…',
        '正在创建 NURBS FK 曲线与约束…'),
    'Building IK/FK limb rig': (
        'IK/FK 팔·다리 리그 빌드 중',
        'IK/FK 腕・脚リグをビルド中',
        '正在构建 IK/FK 四肢绑定'),
    'Creating IK/FK chains, foot roll & constraints…': (
        'IK/FK 체인, 발 롤 및 컨스트레인트를 구성하고 있습니다…',
        'IK/FK チェーン・フットロール・コンストレイントを構築しています…',
        '正在构建 IK/FK 链、脚部滚动与约束…'),
    'Building foot roll rig': (
        '발 롤 리그 빌드 중',
        'フットロールリグをビルド中',
        '正在构建脚部滚动绑定'),
    'Detecting foot mesh contacts & building pivots…': (
        '발 메시 접지점을 측정하고 피벗을 구성하고 있습니다…',
        '足メッシュの接地点を検出しピボットを構築しています…',
        '正在检测脚部网格触地点并构建枢轴…'),
    'Detecting spine, neck & head': (
        '척추 · 목 · 머리 감지 중',
        '背骨・首・頭を検出中',
        '正在检测脊柱、颈部与头部'),
    'Scanning spine, neck & head hierarchy…': (
        '척추, 목, 머리 계층 구조를 스캔하고 있습니다…',
        '背骨・首・頭の階層構造をスキャンしています…',
        '正在扫描脊柱、颈部和头部层级…'),
    'Building spine, neck & head rig': (
        '척추 · 목 · 머리 리그 빌드 중',
        '背骨・首・頭リグをビルド中',
        '正在构建脊柱、颈部与头部绑定'),
    'Building spline IK/FK spine, circle Neck & cube Head…': (
        '스플라인 IK/FK 척추와 원형 목, 큐브 머리 컨트롤러를 만들고 있습니다…',
        'スプライン IK/FK 背骨と円形首・キューブ頭コントロールを作成しています…',
        '正在构建样条 IK/FK 脊柱、圆形颈部与立方体头部控制器…'),
    'Building neck & head controls': (
        '목 · 머리 컨트롤러 빌드 중',
        '首・頭コントロールをビルド中',
        '正在构建颈部与头部控制器'),
    'Creating circle Neck & cube Head controls…': (
        '원형 목과 큐브 머리 컨트롤러를 생성하고 있습니다…',
        '円形首とキューブ頭コントロールを作成しています…',
        '正在创建圆形颈部和立方体头部控制器…'),
    'Building finger roll rig': (
        '손가락 롤 리그 빌드 중',
        '指ロールリグをビルド中',
        '正在构建手指卷曲绑定'),
    'Setting up finger curl, spread & grip controls…': (
        '손가락 굽힘, 펼침 및 그립 컨트롤러를 설정하고 있습니다…',
        '指のカール・スプレッド・グリップ設定を作成しています…',
        '正在设置手指弯曲、展开与握拳控制…'),
    'Creating biped guides': (
        '바이페드 가이드 생성 중',
        'バイペッドガイドを作成中',
        '正在创建两足引导骨架'),
    'Generating guide skeleton…': (
        '가이드 스켈레톤을 생성하고 있습니다…',
        'ガイドスケルトンを生成しています…',
        '正在生成引导骨架…'),
    'Building full biped rig': (
        '전체 바이페드 리그 빌드 중',
        'フルバイペッドリグをビルド中',
        '正在构建完整两足绑定'),
    'Building spine, neck, head, arms, legs & fingers…': (
        '척추, 목, 머리, 팔, 다리, 손가락 전체 리그를 구축하고 있습니다…',
        '背骨・首・頭・腕・脚・指のフルリグを構築しています…',
        '正在构建脊柱、颈部、头部、手臂、腿部与手指绑定…'),
    'Removing biped rig': (
        '바이페드 리그 제거 중',
        'バイペッドリグを削除中',
        '正在移除两足绑定'),
    'Restoring joints to rest pose…': (
        '조인트를 기본 포즈로 되돌리고 있습니다…',
        'ジョイントをレストポーズに戻しています…',
        '正在将骨骼恢复到初始姿势…'),
    'Mirroring controls': (
        '컨트롤러 미러 중',
        'コントローラーをミラー中',
        '正在镜像控制器'),
    'Creating mirrored controls & constraints…': (
        '반대쪽 컨트롤러와 컨스트레인트를 생성하고 있습니다…',
        'ミラーコントローラーとコンストレイントを作成しています…',
        '正在创建镜像控制器与约束…'),
    'Mirroring control shapes': (
        '컨트롤러 모양 미러 중',
        'コントローラー形状をミラー中',
        '正在镜像控制器形状'),
    'Mirroring CV shapes…': (
        'CV 커브 모양을 미러하고 있습니다…',
        'CV カーブ形状をミラーしています…',
        '正在镜像 CV 曲线形状…'),
    'Building eye aim rig': (
        '눈 에임 리그 빌드 중',
        '目エイムリグをビルド中',
        '正在构建眼球瞄准绑定'),
    'Creating eye aim controls…': (
        '눈 시선 컨트롤러를 생성하고 있습니다…',
        '視線コントロールを作成しています…',
        '正在创建眼球瞄准控制器…'),
    'Building face board': (
        '페이스 보드 빌드 중',
        'フェイスボードをビルド中',
        '正在构建面部面板'),
    'Creating 2D face board sliders & blendshape links…': (
        '2D 페이스 보드 슬라이더와 블렌드셰이프 연결을 만들고 있습니다…',
        '2D フェイスボードスライダーとブレンドシェイプ接続を作成しています…',
        '正在创建 2D 面部面板滑块与融合变形连接…'),
    'Building facial AI prompt': (
        '페이셜 AI 프롬프트 생성 중',
        'フェイシャル AI プロンプトを作成中',
        '正在生成面部 AI 提示词'),
    'Collecting blendshape morphs…': (
        '블렌드셰이프 모프 목록을 수집하고 있습니다…',
        'ブレンドシェイプモーフ一覧を収集しています…',
        '正在收集融合变形目标列表…'),
    'Building facial joint controls': (
        '페이셜 조인트 컨트롤러 빌드 중',
        'フェイシャルジョイントコントロールをビルド中',
        '正在构建面部骨骼控制器'),
    'Creating facial joint controls…': (
        '얼굴 조인트 컨트롤러를 생성하고 있습니다…',
        '顔ジョイントコントロールを作成しています…',
        '正在创建面部骨骼控制器…'),
    'Organizing rig hierarchy': (
        '리그 계층 정리 중',
        'リグ階層を整理中',
        '正在整理绑定层级'),
    'Grouping controllers, constraints & cleaning empty nodes…': (
        '컨트롤러와 컨스트레인트를 그룹화하고 빈 노드를 정리하고 있습니다…',
        'コントローラーとコンストレイントをグループ化し空ノードを整理しています…',
        '正在将控制器和约束分组并清理空节点…'),
    'Please wait…': (
        '잠시만 기다려 주세요…',
        'しばらくお待ちください…',
        '请稍候…'),
    'Initializing tool interface…': (
        '도구 인터페이스를 초기화하고 있습니다…',
        'ツールインターフェースを初期化しています…',
        '正在初始化工具界面…'),
    'Built-in dictionary covers MMD / VRM / Mixamo / Unreal. For custom bone names, copy the AI prompt below and paste the JSON answer.': (
        '내장 사전은 MMD / VRM / Mixamo / Unreal을 지원합니다. 커스텀 본 이름은 아래 AI 프롬프트를 복사해 JSON 답변을 붙여 넣으세요.',
        '内蔵辞書は MMD / VRM / Mixamo / Unreal に対応します。カスタムボーン名は下の AI プロンプトをコピーし、JSON 回答を貼り付けてください。',
        '内置词典支持 MMD / VRM / Mixamo / Unreal。若为自定义骨骼名，请复制下方 AI 提示词并粘贴 JSON 回答。'),
    'Matching bone dictionary…': (
        '본 이름 사전과 매칭 중…',
        'ボーン辞書と照合中…',
        '正在匹配骨骼词典…'),
    'Renaming joints and updating expressions…': (
        '조인트 이름 변경 및 Expression 갱신 중…',
        'ジョイント名変更と Expression 更新中…',
        '正在重命名骨骼并更新 Expression…'),
    'Refreshing bone list…': (
        '본 목록 새로고침 중…',
        'ボーン一覧を更新中…',
        '正在刷新骨骼列表…'),
    'Restoring original bone names…': (
        '원래 본 이름으로 복원 중…',
        '元のボーン名に復元中…',
        '正在恢复原始骨骼名…'),
    'Analyzing duplicate bones & expressions…': (
        '중복 본과 Expression 분석 중…',
        '重複ボーンと Expression を解析中…',
        '正在分析重复骨骼和 Expression…'),
    'Building AI cleanup prompt…': (
        'AI 정리 프롬프트 생성 중…',
        'AI 整理プロンプトを作成中…',
        '正在生成 AI 清理提示词…'),
    'Transferring weights and cleaning bones & expressions…': (
        '웨이트 이관 및 본 · Expression 정리 중…',
        'ウェイト移行とボーン・Expression 整理中…',
        '正在转移权重并清理骨骼和 Expression…'),
    'Copy AI AS prep prompt (any character)': (
        'AI AS 준비 프롬프트 복사 (모든 캐릭터 지원)',
        'AI AS 準備プロンプトをコピー（全キャラ対応）',
        '复制 AI AS 准备提示词（支持任意角色）'),
    "Copies a modern prompt with this character's bones & expressions so any AI returns a combined rename + cleanup JSON for Advanced Skeleton.": (
        '이 캐릭터의 본과 Expression 정보를 담은 최신 프롬프트를 복사합니다. AI가 Advanced Skeleton용 통합 이름변경+정리 JSON을 반환합니다.',
        'このキャラクターのボーンと Expression 情報を含む最新プロンプトをコピーします。AI が Advanced Skeleton 用の統合リネーム＋整理 JSON を返します。',
        '复制包含当前角色骨骼与 Expression 的现代提示词，任意 AI 均可返回 Advanced Skeleton 专用的重命名+清理综合 JSON。'),
    'Apply AI JSON & prepare AS': (
        'AI JSON 적용 + AS 원클릭 준비',
        'AI JSON 適用＋AS ワンクリック準備',
        '应用 AI JSON 并一键准备 AS'),
    'Applies the pasted AI JSON (rename + cleanup) and runs the full Advanced Skeleton wrist-safe preparation.': (
        '붙여 넣은 AI JSON(이름변경 + 정리)을 적용하고 손목 안전 처리 포함 Advanced Skeleton 전체 준비를 실행합니다.',
        '貼り付けた AI JSON（リネーム＋整理）を適用し、手首安全処理を含む Advanced Skeleton 完全準備を実行します。',
        '应用粘贴的 AI JSON（重命名 + 清理）并执行完整的 Advanced Skeleton 手腕安全准备。'),
    ' · ⚠ {} unmapped core bones (use AI AS prep)': (
        ' · ⚠ 미매핑 코어 본 {}개 (AI AS 준비 사용 권장)',
        ' · ⚠ 未マッピングコアボーン {} 個（AI AS 準備を推奨）',
        ' · ⚠ {} 个核心骨骼未映射（建议使用 AI AS 准备）'),
    'AS ready · renamed {} · deleted {} bones / {} exprs · DQ skins {} · Elbow twists {}{}': (
        'AS 준비 완료 · 이름변경 {} · 삭제 본 {} / 식 {} · DQ 스킨 {} · 전완 트위스트 {}{}',
        'AS 準備完了 · 改名 {} · 削除ボーン {} / 式 {} · DQ スキン {} · 前腕ツイスト {}{}',
        'AS 准备完成 · 重命名 {} · 删除骨 {} / 表达式 {} · DQ 蒙皮 {} · 前臂扭转 {}{}'),
    "Copied AI AS prep prompt ({} bones · {} expressions). Paste the AI's JSON answer below.": (
        'AI AS 준비 프롬프트 복사 완료 (본 {}개 · Expression {}개). AI의 JSON 답변을 아래에 붙여 넣으세요.',
        'AI AS 準備プロンプトをコピー完了（ボーン {} 個・Expression {} 個）。AI の JSON 回答を下に貼り付けてください。',
        '已复制 AI AS 准备提示词（{} 个骨骼 · {} 个 Expression）。请将 AI 返回的 JSON 粘贴到下方。'),
    'Loading {}': (
        '{} 불러오는 중',
        '{} を読み込み中',
        '正在加载 {}'),
    'Quick Menu': (
        '퀵 메뉴',
        'クイックメニュー',
        '快速菜单'),
    'Auto-detect and build Spine, Neck, Head, Clavicles, Arms, Legs and Fingers in one click.': (
        '척추, 목, 머리, 쇄골, 팔, 다리, 손가락을 원클릭으로 자동 감지해 한 번에 빌드합니다.',
        '背骨・首・頭・鎖骨・腕・脚・指をワンクリックで自動検出し一括ビルドします。',
        '一键自动检测并同时构建脊柱、颈部、头部、锁骨、手臂、腿部与手指。'),
    'Left Fingers': (
        '왼손 손가락',
        '左手の指',
        '左手手指'),
    'Right Fingers': (
        '오른손 손가락',
        '右手の指',
        '右手手指'),
    'Detecting spine, neck & head…': (
        '척추 · 목 · 머리 감지 중…',
        '背骨・首・頭を検出中…',
        '正在检测脊柱、颈部与头部…'),
    'Detecting arms & clavicles…': (
        '팔 · 쇄골 감지 중…',
        '腕・鎖骨を検出中…',
        '正在检测手臂与锁骨…'),
    'Detecting legs & feet…': (
        '다리 · 발 감지 중…',
        '脚・足を検出中…',
        '正在检测腿部与脚部…'),
    'Auto-detecting left & right fingers…': (
        '왼손 · 오른손 손가락 자동 감지 중…',
        '左右の指を自動検出中…',
        '正在自动检测左右手手指…'),
    'Detection complete': (
        '감지 완료',
        '検出完了',
        '检测完成'),
    'Auto-detecting hands & finger chains…': (
        '양손과 손가락 체인 자동 감지 중…',
        '両手と指チェーンを自動検出中…',
        '正在自动检测双手与手指链…'),
    '1/7 Detecting full character skeleton…': (
        '1/7 전체 캐릭터 스켈레톤 감지 중…',
        '1/7 キャラクター全体のスケルトンを検出中…',
        '1/7 正在检测完整角色骨架…'),
    '2/7 Creating Main root control…': (
        '2/7 메인 루트 컨트롤러 생성 중…',
        '2/7 メインルートコントローラーを作成中…',
        '2/7 正在创建主根控制器…'),
    '3/7 Building Spine, Neck & Head…': (
        '3/7 척추 · 목(원) · 머리(큐브) 빌드 중…',
        '3/7 背骨・首（円）・頭（キューブ）をビルド中…',
        '3/7 正在构建脊柱、颈部（圆）与头部（立方体）…'),
    '4/7 Building Clavicle controls…': (
        '4/7 쇄골 컨트롤러 빌드 중…',
        '4/7 鎖骨コントローラーをビルド中…',
        '4/7 正在构建锁骨控制器…'),
    '5/7 Building Arms (IK/FK)…': (
        '5/7 팔 (IK/FK) 빌드 중…',
        '5/7 腕（IK/FK）をビルド中…',
        '5/7 正在构建手臂（IK/FK）…'),
    '6/7 Building Legs (IK/FK + FootRoll)…': (
        '6/7 다리 (IK/FK + 발 롤) 빌드 중…',
        '6/7 脚（IK/FK＋フットロール）をビルド中…',
        '6/7 正在构建腿部（IK/FK + 脚部滚动）…'),
    '7/7 Building auto-detected Finger controls…': (
        '7/7 자동감지 손가락 컨트롤러 빌드 중…',
        '7/7 自動検出した指コントローラーをビルド中…',
        '7/7 正在构建自动检测的手指控制器…'),
    'separate root above waist': (
        '허리 위 별도 루트',
        '腰の上に別ルートあり',
        '腰部上方有独立根骨骼'),
    'waist is top root': (
        '허리가 최상위 루트',
        '腰が最上位ルート',
        '腰部为最顶层根骨骼'),
    'Spine not detected.': (
        '척추를 감지하지 못했습니다.',
        '背骨を検出できませんでした。',
        '未检测到脊柱。'),
    'No hand / finger joints detected in the scene.': (
        '씬에서 손 / 손가락 조인트를 찾지 못했습니다.',
        'シーン内で手・指ジョイントが見つかりませんでした。',
        '场景中未检测到手部/手指骨骼。'),
    'No finger chains (2+ joints) were found on the detected hands.': (
        '감지된 손 아래에서 손가락 체인(2개 이상 조인트)을 찾지 못했습니다.',
        '検出された手の下に指チェーン（2 ジョイント以上）が見つかりませんでした。',
        '在检测到的手部下未找到手指链（2 个及以上骨骼）。'),
    'No character skeleton detected. Import a character or scan bones first.': (
        '캐릭터 스켈레톤을 감지하지 못했습니다. 먼저 모델을 가져오거나 본을 확인하세요.',
        'キャラクタースケルトンが検出されませんでした。先にモデルを読み込んでください。',
        '未检测到角色骨架。请先导入角色模型。'),
    'Main': (
        '메인',
        'メイン',
        '主控'),
    'No rig parts could be built. Check the detection report.': (
        '빌드할 수 있는 리그 부위가 없습니다. 감지 리포트를 확인하세요.',
        'ビルド可能なリグ部位がありません。検出レポートを確認してください。',
        '没有可构建的绑定部位。请检查检测报告。'),
    'No Quick Rig found in the scene.': (
        '씬에 퀵 리그가 없습니다.',
        'シーンにクイックリグが見つかりません。',
        '场景中未找到快速绑定。'),
    'Root: {} ({})': (
        '루트: {} ({})',
        'ルート: {} ({})',
        '根骨骼：{}（{}）'),
    'Spine: {} → {} ({} joints){}': (
        '척추: {} → {} ({}개 조인트){}',
        '背骨: {} → {}（{} ジョイント）{}',
        '脊柱：{} → {}（{} 个骨骼）{}'),
    'Clavicles: L={} · R={}': (
        '쇄골: 좌={} · 우={}',
        '鎖骨: 左={} · 右={}',
        '锁骨：左={} · 右={}'),
    'Building {} hand finger controls…': (
        '{} 손가락 컨트롤러 빌드 중…',
        '{}手の指コントローラーをビルド中…',
        '正在构建{}手手指控制器…'),
    '{} Limbs': (
        '팔·다리 {}개',
        '手足 {} 箇所',
        '{} 个四肢'),
    'Multiple Quick Rigs found. Select the QuickRig group or Main control to remove.': (
        '퀵 리그가 여러 개 있습니다. 제거할 QuickRig 그룹이나 메인 컨트롤러를 선택한 뒤 실행하세요.',
        'クイックリグが複数あります。削除する QuickRig グループまたはメインコントローラーを選択してください。',
        '场景中存在多个快速绑定。请先选中要移除的 QuickRig 组或主控制器。'),
    '{} not detected.': (
        '{} 감지 안 됨.',
        '{} は検出されませんでした。',
        '未检测到 {}。'),
    '{}: {} fingers ({} joints) [{}]': (
        '{}: 손가락 {}개 ({}개 조인트) [{}]',
        '{}: 指 {} 本（{} ジョイント）[{}]',
        '{}：{} 根手指（{} 个骨骼）[{}]'),
    '{} Clavicles': (
        '쇄골 {}개',
        '鎖骨 {} 個',
        '{} 个锁骨'),
    '{} Finger FK / {} Roll': (
        '손가락 FK {}개 / 통합 롤 {}개',
        '指 FK {} 個 / ロール {} 個',
        '{} 个手指 FK / {} 个手部滚动'),
    'Spine skipped: {}': (
        '척추 건너뜀: {}',
        '背骨をスキップ: {}',
        '已跳过脊柱：{}'),
    'Neck/Head skipped: {}': (
        '목/머리 건너뜀: {}',
        '首/頭をスキップ: {}',
        '已跳过颈部/头部：{}'),
    '1. Auto-detect whole character': (
        '1. 전체 캐릭터 자동 감지',
        '1. キャラクター全体を自動検出',
        '1. 自动检测整个角色'),
    'Works directly on any imported character skeleton (MMD / VRM / Mixamo / Unreal / Standard / AS) — no guide joints needed.': (
        '가이드 조인트 없이 가져온 캐릭터 스켈레톤(MMD / VRM / Mixamo / Unreal / 표준 / AS)에 바로 작동합니다.',
        'ガイドジョイント不要で、インポート済みスケルトン（MMD / VRM / Mixamo / Unreal / 標準 / AS）にそのまま動作します。',
        '无需引导骨骼，直接适用于任意导入的角色骨架（MMD / VRM / Mixamo / Unreal / 标准 / AS）。'),
    "Not detected yet · press 'Detect whole character'": (
        "아직 감지 안 함 · '전체 캐릭터 자동 감지' 버튼을 누르세요",
        '未検出 · 「キャラクター全体を自動検出」を押してください',
        '尚未检测 · 请点击“自动检测整个角色”'),
    'Main root control': (
        '메인 루트 컨트롤러',
        'メインルートコントローラー',
        '主根控制器'),
    'Spine (IK/FK + Hips)': (
        '척추 (IK/FK + Hips)',
        '背骨（IK/FK＋Hips）',
        '脊柱（IK/FK + Hips）'),
    'Clavicles (L / R)': (
        '쇄골 / 어깨 (좌 / 우)',
        '鎖骨（左 / 右）',
        '锁骨（左 / 右）'),
    'Left Arm (IK/FK)': (
        '왼팔 (IK/FK)',
        '左腕（IK/FK）',
        '左臂（IK/FK）'),
    'Right Arm (IK/FK)': (
        '오른팔 (IK/FK)',
        '右腕（IK/FK）',
        '右臂（IK/FK）'),
    'Left Leg (IK/FK + FootRoll)': (
        '왼다리 (IK/FK + 발 롤)',
        '左脚（IK/FK＋フットロール）',
        '左腿（IK/FK + 脚部滚动）'),
    'Right Leg (IK/FK + FootRoll)': (
        '오른다리 (IK/FK + 발 롤)',
        '右脚（IK/FK＋フットロール）',
        '右腿（IK/FK + 脚部滚动）'),
    'Auto-detect finger controls (L / R)': (
        '손가락 컨트롤러 자동감지 (좌 / 우)',
        '指コントローラー自動検出（左 / 右）',
        '自动检测手指控制器（左 / 右）'),
    'Whole-character detection report appears here.': (
        '전체 캐릭터 감지 결과가 여기에 표시됩니다.',
        'キャラクター全体の検出レポートがここに表示されます。',
        '整个角色的检测报告将显示在这里。'),
    '2. 1-Click Full Rig Build': (
        '2. 원클릭 전체 리그 빌드',
        '2. ワンクリック一括リグビルド',
        '2. 一键构建完整绑定'),
    'Builds every checked body part at once in a single Ctrl+Z step, just like Advanced Skeleton.': (
        'Advanced Skeleton처럼 체크된 모든 부위를 한 번에 빌드합니다 (Ctrl+Z 한 번으로 전체 되돌리기 가능).',
        'Advanced Skeleton のようにチェック済みの全部位を一括ビルドします（Ctrl+Z 1 回で元に戻せます）。',
        '像 Advanced Skeleton 一样一键构建所有勾选部位（支持单次 Ctrl+Z 撤销）。'),
    'Individual finger FK rings': (
        '손가락 개별 FK 링 컨트롤러',
        '指ごとの個別 FK リングコントローラー',
        '单根手指 FK 环形控制器'),
    'Creates phalanx-aligned FK ring controls on every auto-detected finger joint.': (
        '자동감지된 모든 손가락 마디 방향에 딱 맞는 개별 FK 링 컨트롤러를 생성합니다.',
        '自動検出したすべての指関節の向きに合わせた個別 FK リングコントローラーを作成します。',
        '为每个自动检测到的手指关节创建贴合指节方向的独立 FK 环形控制器。'),
    'Master finger roll / grip': (
        '손가락 통합 롤 / 그립 컨트롤러',
        'マスター指ロール・グリップコントローラー',
        '手部总控滚动/握拳控制器'),
    'Adds a hand Fist / Relax / Spread / Curl controller layered on top of the finger FK rings.': (
        '개별 FK 링 위에 Fist / Relax / Spread / 손가락별 Curl 통합 컨트롤러를 레이어로 추가합니다.',
        '個別 FK リングの上に Fist / Relax / Spread / 指別 Curl の統合コントローラーを重ねて追加します。',
        '在独立 FK 环形控制器之上叠加 Fist / Relax / Spread / 单指弯曲总控器。'),
    'Advanced: spine, IK space & stretch': (
        '고급: 척추 · IK 공간 · 스트레치',
        '詳細: 背骨・IK 空間・ストレッチ',
        '高级：脊柱、IK 空间与拉伸'),
    'Detecting whole character': (
        '전체 캐릭터 감지 중',
        'キャラクター全体を検出中',
        '正在检测整个角色'),
    'Scanning spine, neck, head, limbs & fingers…': (
        '척추, 목, 머리, 팔·다리, 손가락을 스캔하고 있습니다…',
        '背骨・首・頭・手足・指をスキャンしています…',
        '正在扫描脊柱、颈部、头部、四肢与手指…'),
    'Building full character rig': (
        '전체 캐릭터 리그 빌드 중',
        'フルキャラクターリグをビルド中',
        '正在构建完整角色绑定'),
    'Building Main, Spine, Neck, Head, Arms, Legs & Fingers…': (
        '메인, 척추, 목, 머리, 팔, 다리, 손가락 컨트롤러를 빌드하고 있습니다…',
        'メイン・背骨・首・頭・腕・脚・指コントローラーをビルドしています…',
        '正在构建主控、脊柱、颈部、头部、手臂、腿部与手指控制器…'),
    'Building auto-detected finger controls': (
        '자동감지 손가락 컨트롤러 빌드 중',
        '自動検出した指コントローラーをビルド中',
        '正在构建自动检测的手指控制器'),
    'Auto-detecting hands & building finger controls…': (
        '양손과 손가락을 자동감지하고 컨트롤러를 생성하고 있습니다…',
        '両手と指を自動検出しコントローラーを作成しています…',
        '正在自动检测双手并生成手指控制器…'),
    'Removing Quick Rig': (
        '퀵 리그 제거 중',
        'クイックリグを削除中',
        '正在移除快速绑定'),
    'Removing controls and restoring rest pose…': (
        '컨트롤러를 정리하고 기본 포즈로 되돌리고 있습니다…',
        'コントローラーを削除しレストポーズへ復元しています…',
        '正在移除控制器并恢复初始姿势…'),
    'Detect whole character': (
        '전체 캐릭터 자동 감지',
        'キャラクター全体を自動検出',
        '自动检测整个角色'),
    'Auto-detects Root, Spine, Neck, Head, Clavicles, Arms, Legs and Left/Right Fingers in one pass.': (
        '루트, 척추, 목, 머리, 쇄골, 팔, 다리, 좌우 손가락을 한 번에 자동 감지합니다.',
        'ルート・背骨・首・頭・鎖骨・腕・脚・左右の指を一括で自動検出します。',
        '一次自动检测根骨骼、脊柱、颈部、头部、锁骨、手臂、腿部和左右手手指。'),
    '1-Click Build Full Rig (All Parts)': (
        '원클릭 전체 리그 빌드 (모든 부위)',
        'ワンクリック一括リグビルド（全部位）',
        '一键构建完整绑定（全部部位）'),
    'Auto-detects if needed and builds Main, Spine, Neck, Head, Clavicles, Arms, Legs (+ FootRoll) and Finger controls in one click.': (
        '필요 시 자동 감지 후 메인, 척추, 목(원), 머리(큐브), 쇄골, 팔, 다리(발 롤), 손가락 컨트롤러를 원클릭으로 빌드합니다.',
        '必要に応じて自動検出し、メイン・背骨・首（円）・頭（キューブ）・鎖骨・腕・脚（フットロール）・指コントローラーを一括ビルドします。',
        '按需自动检测后，一键构建主控、脊柱、颈部（圆）、头部（立方体）、锁骨、手臂、腿部（脚部滚动）和手指控制器。'),
    'No character skeleton detected.': (
        '캐릭터 스켈레톤이 감지되지 않았습니다.',
        'キャラクタースケルトンが検出されませんでした。',
        '未检测到角色骨架。'),
    "Whole character detected · press '1-Click Build Full Rig' to build.": (
        "전체 캐릭터 감지 완료 · '원클릭 전체 리그 빌드'를 눌러 바로 생성하세요.",
        'キャラクター全体を検出完了 · 「ワンクリック一括リグビルド」で作成できます。',
        '整个角色检测完成 · 点击“一键构建完整绑定”即可生成。'),
    'Already have a skeleton? Auto-detect & build Spine, Neck, Head, Arms, Legs & Fingers in one click.': (
        '이미 스켈레톤이 있나요? 척추·목·머리·팔·다리·손가락을 원클릭으로 한 번에 빌드하세요.',
        'すでにスケルトンがありますか？背骨・首・頭・腕・脚・指をワンクリックで一括ビルドできます。',
        '已有骨骼？一键自动检测并同时构建脊柱、颈部、头部、手臂、腿部与手指。'),
    'Auto-detected finger controls only': (
        '자동감지 손가락 컨트롤러만 빌드',
        '自動検出した指コントローラーのみビルド',
        '仅构建自动检测的手指控制器'),
    'Auto-detects Left & Right hands and builds finger FK rings + Finger Roll controllers only.': (
        '좌/우 손을 자동 감지해 손가락 개별 FK 링과 통합 롤 컨트롤러만 생성합니다.',
        '左右の手を自動検出し、指の個別 FK リングと統合ロールコントローラーのみを作成します。',
        '自动检测左右手，仅创建手指独立 FK 环形控制器与总控滚动控制器。'),
    'Select Main': (
        '메인 선택',
        'メインを選択',
        '选中主控'),
    'Remove Quick Rig': (
        '퀵 리그 제거',
        'クイックリグを削除',
        '移除快速绑定'),
    'Built: {}': (
        '빌드 완료: {}',
        'ビルド完了: {}',
        '已构建：{}'),
    'Quick Rig built: {}': (
        '퀵 리그 빌드 완료: {}',
        'クイックリグをビルド完了: {}',
        '快速绑定构建完成：{}'),
    'Built auto-detected fingers: {} FK rings · {} Finger Roll': (
        '자동감지 손가락 빌드 완료: 개별 FK 링 {}개 · 통합 롤 {}개',
        '自動検出した指をビルド完了: FK リング {} 個 · 指ロール {} 個',
        '自动检测手指构建完成：{} 个 FK 环 · {} 个手部滚动'),
    'Quick Rig removed · {} joints restored to rest': (
        '퀵 리그 제거 완료 · 조인트 {}개 기본 포즈 복원',
        'クイックリグを削除完了 · {} ジョイントをレストポーズに復元',
        '快速绑定已移除 · 已将 {} 个骨骼恢复到初始姿势'),
    'Detected: Spine {} · Limbs {}/4 · Hands {}/2 · Ready to build': (
        '감지 완료: 척추 {} · 팔·다리 {}/4 · 양손 {}/2 · 빌드 준비됨',
        '検出完了: 背骨 {} · 手足 {}/4 · 両手 {}/2 · ビルド可能',
        '检测完成：脊柱 {} · 四肢 {}/4 · 双手 {}/2 · 可以构建'),
    'No skeleton found. Use NameMatcher (step 1) or create Fit Guides first.': (
        '스켈레톤을 찾지 못했습니다. 1단계 NameMatcher를 실행하거나 Fit 가이드를 먼저 생성하세요.',
        'スケルトンが見つかりません。手順 1 の NameMatcher を実行するか Fit ガイドを作成してください。',
        '未找到骨架。请先运行第 1 步 NameMatcher 或创建适配引导骨架。'),
    'Measuring matched character…': (
        '매칭된 캐릭터 크기 측정 중…',
        'マッチ済みキャラクターの寸法を測定中…',
        '正在测量已匹配角色的尺寸…'),
    'Creating Fit Guides…': (
        'Fit 가이드 생성 중…',
        'Fit ガイドを作成中…',
        '正在创建适配引导骨架…'),
    'Snapping guide joints to matched skeleton…': (
        '가이드 조인트를 매칭된 스켈레톤에 스냅 중…',
        'ガイドジョイントをマッチ済みスケルトンにスナップ中…',
        '正在将引导骨骼吸附到已匹配的骨架…'),
    'Orienting & mirroring Fit Guides…': (
        'Fit 가이드 방향 정렬 및 좌우 미러 중…',
        'Fit ガイドの方向整列と左右ミラー中…',
        '正在定向并镜像适配引导骨架…'),
    '1/8 Resolving skeleton & NameMatcher slots…': (
        '1/8 스켈레톤 및 NameMatcher 슬롯 확인 중…',
        '1/8 スケルトンと NameMatcher スロットを確認中…',
        '1/8 正在解析骨架与 NameMatcher 槽位…'),
    '2/8 Creating Main & COG hierarchy…': (
        '2/8 Main 및 COG 계층 생성 중…',
        '2/8 Main と COG 階層を作成中…',
        '2/8 正在创建 Main 与 COG 层级…'),
    '3/8 Building Spine, Neck & Head…': (
        '3/8 척추 · 목(원) · 머리(큐브) 빌드 중…',
        '3/8 背骨・首（円）・頭（キューブ）をビルド中…',
        '3/8 正在构建脊柱、颈部（圆）与头部（立方体）…'),
    '4/8 Building Clavicles & Arms (IK/FK)…': (
        '4/8 쇄골 및 양팔 (IK/FK) 빌드 중…',
        '4/8 鎖骨と両腕（IK/FK）をビルド中…',
        '4/8 正在构建锁骨与双臂（IK/FK）…'),
    '5/8 Building Legs (IK/FK + FootRoll)…': (
        '5/8 양다리 (IK/FK + 발 롤) 빌드 중…',
        '5/8 両脚（IK/FK＋フットロール）をビルド中…',
        '5/8 正在构建双腿（IK/FK + 脚部滚动）…'),
    '6/8 Wiring arm & forearm twist distribution…': (
        '6/8 상완 · 전완 트위스트 분산 연결 중…',
        '6/8 上腕・前腕ツイスト分散を接続中…',
        '6/8 正在连接上臂与前臂扭转分配…'),
    '7/8 Building auto-detected Finger FK & Roll…': (
        '7/8 자동감지 손가락 FK 링 & 통합 롤 빌드 중…',
        '7/8 自動検出の指 FK リングとロールをビルド中…',
        '7/8 正在构建自动检测的手指 FK 与滚动控制…'),
    '8/8 Building Eye Aim & Jaw controls…': (
        '8/8 눈 에임 & 턱 컨트롤러 빌드 중…',
        '8/8 目エイムと顎コントローラーをビルド中…',
        '8/8 正在构建眼球瞄准与下巴控制器…'),
    'Select the biped Main control (or anything in the rig) first.': (
        '먼저 바이페드 Main 컨트롤러(또는 리그 내 오브젝트)를 선택하세요.',
        '先にバイペッドの Main コントローラー（またはリグ内のノード）を選択してください。',
        '请先选中两足绑定的 Main 控制器（或绑定内任意对象）。'),
    'Height must be positive.': (
        '키는 0보다 커야 합니다.',
        '身長は正の値である必要があります。',
        '身高必须为正数。'),
    'Match at least Root_M in NameMatcher before snapping Fit Guides.': (
        'Fit 가이드를 스냅하기 전에 NameMatcher에서 최소한 Root_M을 매칭하세요.',
        'Fit ガイドをスナップする前に NameMatcher で少なくとも Root_M をマッチしてください。',
        '吸附引导骨架前请先在 NameMatcher 中至少匹配 Root_M。'),
    'Select one or more character meshes to bind first.': (
        '먼저 바인드할 캐릭터 메시를 하나 이상 선택하세요.',
        '先にバインドするキャラクターメッシュを 1 つ以上選択してください。',
        '请先选择一个或多个要绑定的角色网格。'),
    'No deform joints found in the Biped skeleton.': (
        '바이페드 스켈레톤에서 디폼 조인트를 찾지 못했습니다.',
        'バイペッドスケルトンにデフォームジョイントが見つかりません。',
        '未在两足骨架中找到变形骨骼。'),
    'Selected mesh(es) already have a skinCluster.': (
        '선택한 메시에 이미 skinCluster가 연결되어 있습니다.',
        '選択したメッシュにはすでに skinCluster があります。',
        '所选网格已存在 skinCluster。'),
    'The skeleton is skinned: mirroring would rebuild the right-side joints.': (
        '이미 스킨된 스켈레톤입니다: 미러를 실행하면 오른쪽 조인트가 재생성되어 스킨이 깨집니다.',
        'スキン済みのスケルトンです: ミラーすると右側ジョイントが再作成されます。',
        '骨架已蒙皮：镜像会重建右侧骨骼。'),
    'The skeleton is skinned: re-orienting would change the bind pose.': (
        '이미 스킨된 스켈레톤입니다: 방향을 재정렬하면 바인드 포즈가 바뀝니다.',
        'スキン済みのスケルトンです: 方向を再設定するとバインドポーズが変わります。',
        '骨架已蒙皮：重新定向会改变绑定姿势。'),
    'This skeleton already has a biped rig. Remove or Rebuild it first.': (
        '이 스켈레톤에는 이미 바이페드 리그가 있습니다. 먼저 제거 또는 재빌드하세요.',
        'このスケルトンにはすでにバイペッドリグがあります。先に削除または再ビルドしてください。',
        '此骨架已有两足绑定，请先移除或重建。'),
    'NameMatcher is missing a valid Root_M (Waist / Hips) joint.': (
        'NameMatcher에 유효한 Root_M(허리 / 골반) 조인트가 지정되지 않았습니다.',
        'NameMatcher に有効な Root_M（腰 / 骨盤）ジョイントがありません。',
        'NameMatcher 缺少有效的 Root_M（腰部/骨盆）骨骼。'),
    'Skeleton is skinned: mirror / re-orient skipped (bind pose kept).': (
        '스킨된 스켈레톤이므로 미러 / 축 정렬을 건너뛰었습니다 (바인드 포즈 유지).',
        'スキン済みスケルトンのためミラー / 軸整列をスキップしました（バインドポーズ維持）。',
        '骨架已蒙皮：已跳过镜像与重新定向（保持绑定姿势）。'),
    "Biped joint '{}' not found under '{}'.": (
        "'{}' 아래에서 바이페드 조인트 '{}'를 찾지 못했습니다.",
        "'{}' の下にバイペッドジョイント '{}' が見つかりません。",
        "在 '{}' 下未找到两足骨骼 '{}'。"),
    "Several '{}' joints found. Select the skeleton to use.": (
        "'{}' 조인트가 여러 개 있습니다. 사용할 스켈레톤을 선택하세요.",
        "'{}' ジョイントが複数見つかりました。使用するスケルトンを選択してください。",
        "找到多个 '{}' 骨骼，请选择要使用的骨架。"),
    'IK Spine fallback to FK: {}': (
        'IK 척추 생성 실패로 FK 척추로 전환됨: {}',
        'IK 背骨を FK にフォールバック: {}',
        'IK 脊柱回退为 FK：{}'),
    'Scanning character joints…': (
        '캐릭터 조인트 스캔 중…',
        'キャラクタージョイントをスキャン中…',
        '正在扫描角色骨骼…'),
    'Checking fingers on matched hands…': (
        '매칭된 손의 손가락 확인 중…',
        'マッチした手の指を確認中…',
        '正在检查已匹配手部的手指…'),
    'NameMatcher ready': (
        'NameMatcher 매칭 완료',
        'NameMatcher 準備完了',
        'NameMatcher 已就绪'),
    'Scanning scene bones…': (
        '씬 본 스캔 중…',
        'シーンボーンをスキャン中…',
        '正在扫描场景骨骼…'),
    'Building AI NameMatcher prompt…': (
        'AI NameMatcher 프롬프트 생성 중…',
        'AI NameMatcher プロンプトを作成中…',
        '正在生成 AI NameMatcher 提示词…'),
    'Matching preset slots…': (
        '프리셋 슬롯 매칭 중…',
        'プリセットスロットを照合中…',
        '正在匹配预设槽位…'),
    'Running geometry & hierarchy auto-detection…': (
        '계층 및 3D 형태 기반 자동 감지 중…',
        '階層と 3D 形状による自動検出を実行中…',
        '正在执行层级与 3D 几何自动检测…'),
    'Matching eyes, jaw & twist bones…': (
        '눈, 턱, 트위스트 본 매칭 중…',
        '目・顎・ツイストボーンを照合中…',
        '正在匹配眼睛、下巴与扭转骨…'),
    'NameMatcher JSON is empty.': (
        'NameMatcher JSON이 비어 있습니다.',
        'NameMatcher JSON が空です。',
        'NameMatcher JSON 为空。'),
    '1. NameMatcher (any existing skeleton)': (
        '1. NameMatcher (기존 스켈레톤 자동 매칭)',
        '1. NameMatcher（既存スケルトン自動マッチ）',
        '1. NameMatcher（匹配任意现有骨架）'),
    'Have an imported character (MMD / VRM / Mixamo / Unreal / FBX / Custom)? Pick a preset and click Match skeleton — or skip straight to step 2 if you only have a mesh.': (
        '이미 가져온 캐릭터(MMD / VRM / Mixamo / Unreal / FBX / 커스텀)가 있나요? 프리셋을 고르고 스켈레톤 매칭을 누르세요. 메시만 있다면 2단계로 바로 이동하세요.',
        '読み込み済みキャラ（MMD / VRM / Mixamo / Unreal / FBX / カスタム）がある場合はプリセットを選んで「スケルトンをマッチ」を押します。メッシュのみの場合は手順 2 へ進みます。',
        '已有导入的角色骨架（MMD / VRM / Mixamo / Unreal / FBX / 自定义）？选择预设并点击“匹配骨架”；如果只有网格，可直接跳到第 2 步。'),
    "Not matched yet · click 'Match skeleton' or create Fit Guides below": (
        "아직 매칭 안 함 · '스켈레톤 매칭'을 누르거나 아래에서 Fit 가이드를 생성하세요",
        '未マッチ · 「スケルトンをマッチ」を押すか下で Fit ガイドを作成してください',
        '尚未匹配 · 点击“匹配骨架”或在下方创建适配引导骨架'),
    'Advanced: AI Auto-Match & Save / Load NameMatcher preset': (
        '고급: AI 자동 매칭 · NameMatcher 프리셋 저장 / 불러오기',
        '詳細: AI 自動マッチ・NameMatcher プリセット保存 / 読込',
        '高级：AI 自动匹配与保存/加载 NameMatcher 预设'),
    'Paste NameMatcher JSON here, e.g. {"Root_M": "Hips", "UpperArm_L": "arm_l"}': (
        'NameMatcher JSON을 여기에 붙여 넣으세요. 예: {"Root_M": "Hips", "UpperArm_L": "arm_l"}',
        'NameMatcher JSON をここに貼り付け（例: {"Root_M": "Hips", "UpperArm_L": "arm_l"}）',
        '在此粘贴 NameMatcher JSON，例如 {"Root_M": "Hips", "UpperArm_L": "arm_l"}'),
    '2. Fit Skeleton & Quick Skin Bind (optional)': (
        '2. Fit 가이드 생성 & 원클릭 스킨 바인드 (선택)',
        '2. Fit ガイド作成 & クイックスキンバインド（任意）',
        '2. 适配引导骨架与快速蒙皮绑定（可选）'),
    'No skeleton yet? Auto-fit guides to your mesh, adjust only the Left (_L) & Center joints, Mirror L → R, then Bind Mesh. Skip this step if your character is already skinned!': (
        '아직 스켈레톤이 없다면 메시 크기에 맞춰 가이드를 생성한 뒤 왼쪽(_L)·중앙만 맞추고 미러 후 스킨 바인드하세요. 이미 스킨된 캐릭터라면 이 단계를 건너뛰세요!',
        'スケルトンがない場合はメッシュに合わせてガイドを作成し、左（_L）と中央だけ調整してミラー後にバインドします。スキン済みキャラはスキップできます。',
        '还没有骨架？按网格自动适配创建引导骨骼，仅调整左侧（_L）与中心后镜像并蒙皮。若角色已蒙皮，可跳过此步！'),
    'Auto-fit mesh': (
        '메시 크기 자동 맞춤',
        'メッシュ寸法に自動フィット',
        '自动适配网格尺寸'),
    'Automatically measures the selected (or visible) character mesh height and floor.': (
        '선택한 메시(또는 보이는 캐릭터 메시)의 키와 바닥 높이를 자동 측정해 가이드를 배치합니다.',
        '選択中（または表示中）のメッシュの身長と床位置を自動測定してガイドを配置します。',
        '自动测量选中（或可见）角色网格的身高和地面位置并放置引导骨架。'),
    'Eyes & Jaw': (
        '눈 & 턱',
        '目・顎',
        '眼睛与下巴'),
    '3. Build Biped Rig (1-Click)': (
        '3. 바이페드 리그 원클릭 빌드',
        '3. バイペッドリグ ワンクリックビルド',
        '3. 一键构建两足绑定'),
    'Main › COG › IK/FK Spline Spine · Circle Neck & Cube Head · Clavicles · IK/FK Arms & Legs + FootRoll · Arm/Forearm Twist · Auto Finger FK + Grip · Eye Aim & Jaw': (
        'Main › COG › IK/FK 스플라인 척추 · 원형 목 & 큐브 머리 · 쇄골 · IK/FK 팔·다리 + 발 롤 · 상완/전완 트위스트 · 자동 손가락 FK + 그립 · 눈 에임 & 턱',
        'Main › COG › IK/FK スプライン背骨 · 円形首 & キューブ頭 · 鎖骨 · IK/FK 手足＋フットロール · 上腕/前腕ツイスト · 自動指 FK＋グリップ · 目エイム & 顎',
        'Main › COG › IK/FK 样条脊柱 · 圆形颈与立方体头 · 锁骨 · IK/FK 四肢 + 脚部滚动 · 上臂/前臂扭转 · 自动手指 FK + 握拳 · 眼球瞄准与下巴'),
    'IK/FK Spline Spine': (
        'IK/FK 스플라인 척추',
        'IK/FK スプライン背骨',
        'IK/FK 样条脊柱'),
    'Builds Chest IK, Mid IK, Hips, FK Spine rings and Circle Neck / Cube Head with Follow switches.': (
        '가슴 IK, 허리 중간 IK, Hips, FK 척추 링과 Follow 스위치가 있는 원형 목 / 큐브 머리를 함께 구축합니다.',
        '胸 IK・中間 IK・Hips・FK 背骨リングと Follow スイッチ付きの円形首 / キューブ頭を構築します。',
        '构建胸部 IK、中段 IK、Hips、FK 脊柱环及带跟随开关的圆形颈部/立方体头部。'),
    'Finger FK + Grip Roll': (
        '손가락 FK 링 + 통합 그립',
        '指 FK リング＋統合グリップ',
        '手指 FK 环 + 总控握拳'),
    'Auto-detects all fingers on both hands and builds phalanx FK rings + Fist/Relax/Spread master.': (
        '양손 모든 손가락을 자동감지해 마디별 FK 링과 Fist/Relax/Spread 통합 컨트롤러를 생성합니다.',
        '両手の指を自動検出し、関節ごとの FK リングと Fist/Relax/Spread マスターを作成します。',
        '自动检测双手所有手指并生成指节 FK 环与 Fist/Relax/Spread 总控器。'),
    'Arm / Forearm twists': (
        '상완 / 전완 트위스트 분산',
        '上腕 / 前腕ツイスト分散',
        '上臂 / 前臂扭转分配'),
    'Gimbal-free Quaternion swing-twist distribution on forearm & upper-arm twist joints.': (
        '전완과 상완 트위스트 본에 짐벌 락 없는 쿼터니언 스윙-트위스트 회전을 자동 분배합니다.',
        '前腕・上腕ツイストボーンにジンバルロックなしのクォータニオン回転分散を接続します。',
        '为前臂与上臂扭转骨连接无万向锁的四元数摆动-扭转分配。'),
    'Eye Aim & Jaw': (
        '눈 에임 & 턱 컨트롤러',
        '目エイム & 顎コントロール',
        '眼球瞄准与下巴控制器'),
    'Builds Eye Aim (with FollowHead) and Jaw control when Eye / Jaw joints exist.': (
        '눈 / 턱 조인트가 있으면 FollowHead 스위치가 포함된 눈 에임과 턱 컨트롤러를 자동 생성합니다.',
        '目 / 顎ジョイントがある場合、FollowHead 付きの目エイムと顎コントローラーを自動作成します。',
        '当存在眼球/下巴骨骼时，自动创建带 FollowHead 开关的眼球瞄准与下巴控制器。'),
    '4. Manage & Animate': (
        '4. 관리 & 애니메이션 도구',
        '4. 管理・アニメーションツール',
        '4. 管理与动画工具'),
    'Matching skeleton (NameMatcher)': (
        '스켈레톤 매칭 중 (NameMatcher)',
        'スケルトンをマッチ中 (NameMatcher)',
        '正在匹配骨架 (NameMatcher)'),
    'Matching scene joints to Biped slots…': (
        '씬 조인트를 바이페드 슬롯에 매칭하고 있습니다…',
        'シーンジョイントをバイペッドスロットに照合しています…',
        '正在将场景骨骼匹配到两足槽位…'),
    'Building AI NameMatcher prompt': (
        'AI NameMatcher 프롬프트 생성 중',
        'AI NameMatcher プロンプトを作成中',
        '正在生成 AI NameMatcher 提示词'),
    'Save NameMatcher preset': (
        'NameMatcher 프리셋 저장',
        'NameMatcher プリセットを保存',
        '保存 NameMatcher 预设'),
    'Load NameMatcher preset': (
        'NameMatcher 프리셋 불러오기',
        'NameMatcher プリセットを読み込み',
        '加载 NameMatcher 预设'),
    'Generating FitSkeleton guides…': (
        'FitSkeleton 가이드를 생성하고 있습니다…',
        'FitSkeleton ガイドを生成しています…',
        '正在生成适配引导骨架…'),
    ' (auto-fitted to mesh)': (
        ' (메시 크기 자동 맞춤)',
        '（メッシュ寸法に自動フィット）',
        '（已自动适配网格尺寸）'),
    'Snapping Fit Guides to NameMatcher': (
        'NameMatcher 위치로 Fit 가이드 스냅 중',
        'NameMatcher 位置へ Fit ガイドをスナップ中',
        '正在将引导骨架吸附到 NameMatcher 位置'),
    'Snapping guide skeleton to matched joints…': (
        '매칭된 조인트 위치에 가이드 스켈레톤을 맞추고 있습니다…',
        'マッチしたジョイント位置にガイドスケルトンを合わせています…',
        '正在将引导骨架对齐到已匹配的骨骼位置…'),
    'Binding mesh to Fit Skeleton': (
        'Fit 스켈레톤에 메시 스킨 바인드 중',
        'Fit スケルトンへメッシュをバインド中',
        '正在将网格蒙皮绑定到引导骨架'),
    'Creating Dual Quaternion skinCluster…': (
        'Dual Quaternion skinCluster를 생성하고 있습니다…',
        'Dual Quaternion skinCluster を作成しています…',
        '正在创建双四元数 skinCluster…'),
    'Building Main, Spine, Neck, Head, Clavicles, Limbs, Twists, Fingers & Eyes…': (
        'Main, 척추, 목, 머리, 쇄골, 팔·다리, 트위스트, 손가락, 눈 컨트롤러를 빌드하고 있습니다…',
        'Main・背骨・首・頭・鎖骨・手足・ツイスト・指・目コントローラーをビルドしています…',
        '正在构建 Main、脊柱、颈部、头部、锁骨、四肢、扭转、手指与眼睛控制器…'),
    'Returning to Fit Guides / rest pose': (
        'Fit 가이드 / 기본 포즈로 복귀 중',
        'Fit ガイド / レストポーズへ復帰中',
        '正在返回适配引导 / 初始姿势'),
    'Removing control rig and restoring rest pose…': (
        '컨트롤 리그를 제거하고 조인트를 기본 포즈로 되돌리고 있습니다…',
        'コントロールリグを削除しレストポーズへ戻しています…',
        '正在移除控制绑定并恢复初始姿势…'),
    'Preset': (
        '프리셋',
        'プリセット',
        '预设'),
    'Biped slot': (
        '바이페드 슬롯',
        'バイペッドスロット',
        '两足槽位'),
    'Scene joint (editable)': (
        '매칭된 씬 조인트 (편집 가능)',
        'シーンジョイント（編集可）',
        '场景骨骼（可编辑）'),
    'For custom or unknown bone names, copy the AI NameMatcher prompt and paste the JSON answer below.': (
        '특수/커스텀 본 이름이라면 AI NameMatcher 프롬프트를 복사해 AI의 JSON 답변을 아래에 붙여 넣으세요.',
        'カスタム・不明なボーン名の場合は AI NameMatcher プロンプトをコピーし、JSON 回答を下に貼り付けてください。',
        '若为自定义或未知骨骼名，请复制 AI NameMatcher 提示词并将 JSON 回答粘贴到下方。'),
    'Bind selected mesh(es) to Fit Skeleton (Dual Quaternion)': (
        '선택한 메시를 Fit 스켈레톤에 원클릭 스킨 바인드 (Dual Quaternion)',
        '選択メッシュを Fit スケルトンにワンクリックバインド（Dual Quaternion）',
        '将选中网格一键蒙皮绑定到引导骨架（双四元数）'),
    '1-click Dual Quaternion skinCluster bind of selected meshes to the Fit Skeleton deform joints (skips end nubs).': (
        '선택한 메시를 끝 너브 본을 제외한 Fit 스켈레톤 디폼 조인트에 Dual Quaternion으로 자동 바인드합니다.',
        '選択メッシュを末端ヌブを除いた Fit スケルトンのデフォームジョイントに Dual Quaternion でバインドします。',
        '将选中的网格以双四元数方式一键绑定到引导骨架变形骨骼（自动跳过末端骨骼）。'),
    'Build Biped Rig (1-Click)': (
        '바이페드 리그 원클릭 빌드',
        'バイペッドリグ ワンクリックビルド',
        '一键构建两足绑定'),
    'Builds directly on the NameMatcher skeleton (preserving skin weights) or on your Fit Guides.': (
        'NameMatcher로 매칭된 스켈레톤(스킨 웨이트 100% 보존) 또는 Fit 가이드 위에 리그를 한 번에 구축합니다.',
        'NameMatcher でマッチしたスケルトン（スキンウェイト保持）または Fit ガイド上に一括ビルドします。',
        '直接在 NameMatcher 匹配的骨架（保留蒙皮权重）或适配引导骨架上一键构建。'),
    'Select a row in the NameMatcher table first.': (
        '먼저 NameMatcher 표에서 행을 선택하세요.',
        '先に NameMatcher テーブルの行を選択してください。',
        '请先在 NameMatcher 表格中选择一行。'),
    'Match or assign at least one slot before saving a preset.': (
        '프리셋을 저장하기 전에 최소 한 개 이상의 슬롯을 매칭하거나 지정하세요.',
        'プリセットを保存する前に少なくとも 1 つのスロットを割り当ててください。',
        '保存预设前请至少匹配或指定一个槽位。'),
    "Run 'Match skeleton' in step 1 before snapping Fit Guides.": (
        "Fit 가이드를 스냅하기 전에 먼저 1단계에서 '스켈레톤 매칭'을 실행하세요.",
        'Fit ガイドをスナップする前に手順 1 の「スケルトンをマッチ」を実行してください。',
        '吸附引导骨架前请先在第 1 步点击“匹配骨架”。'),
    'Joint X-Ray ON': (
        '조인트 X-Ray 켜짐',
        'ジョイント X-Ray オン',
        '骨骼 X 光显示已开启'),
    'Joint X-Ray OFF': (
        '조인트 X-Ray 꺼짐',
        'ジョイント X-Ray オフ',
        '骨骼 X 光显示已关闭'),
    'IK Spine': (
        'IK 척추',
        'IK 背骨',
        'IK 脊柱'),
    'Eye Aim': (
        '눈 에임',
        '目エイム',
        '眼球瞄准'),
    'Jaw': (
        '턱',
        '顎',
        '下巴'),
    'Biped controls shown': (
        '바이페드 컨트롤러 표시됨',
        'バイペッドコントローラーを表示',
        '已显示两足控制器'),
    'Biped controls hidden': (
        '바이페드 컨트롤러 숨김',
        'バイペッドコントローラーを非表示',
        '已隐藏两足控制器'),
    'Match skeleton': (
        '스켈레톤 매칭',
        'スケルトンをマッチ',
        '匹配骨架'),
    'Matches scene joints to Biped slots using the selected preset (Auto-Detect works on most rigs).': (
        '선택한 프리셋으로 씬 조인트를 바이페드 슬롯에 매칭합니다 (자동 감지는 대부분 리그에서 동작).',
        '選択したプリセットでシーンジョイントをバイペッドスロットに照合します（自動検出は多くのリグに対応）。',
        '使用所选预设将场景骨骼匹配到两足槽位（自动检测适用于绝大多数骨架）。'),
    'Copy AI NameMatcher prompt': (
        'AI NameMatcher 프롬프트 복사',
        'AI NameMatcher プロンプトをコピー',
        '复制 AI NameMatcher 提示词'),
    "Copies a modern XML prompt with this skeleton's bones so any AI returns exact Biped slot matches.": (
        '현재 스켈레톤의 본 정보를 담은 최신 XML 프롬프트를 복사해 AI가 정확한 바이페드 슬롯 매핑을 반환하도록 합니다.',
        '現在のスケルトンのボーン情報を含む最新 XML プロンプトをコピーし、AI から正確なスロット対応を取得します。',
        '复制包含当前骨架信息的现代 XML 提示词，让任意 AI 返回精准的两足槽位映射。'),
    'Load AI JSON → table': (
        'AI JSON → 표로 불러오기',
        'AI JSON → テーブルに反映',
        '载入 AI JSON → 表格'),
    'Save preset (.json)': (
        '프리셋 저장 (.json)',
        'プリセット保存 (.json)',
        '保存预设 (.json)'),
    'Load preset (.json)': (
        '프리셋 불러오기 (.json)',
        'プリセット読込 (.json)',
        '加载预设 (.json)'),
    'Create Fit Guides': (
        'Fit 가이드 생성',
        'Fit ガイドを作成',
        '创建适配引导骨架'),
    'Snap Guides to NameMatcher': (
        'NameMatcher에 가이드 스냅',
        'NameMatcher へガイドをスナップ',
        '将引导骨架吸附到 NameMatcher'),
    'Creates clean Fit Guides snapped directly to every joint matched in step 1 (Advanced Skeleton FitSkeleton workflow).': (
        '1단계에서 매칭된 모든 조인트 위치에 딱 맞춘 Fit 가이드를 생성합니다 (Advanced Skeleton FitSkeleton 방식).',
        '手順 1 でマッチしたすべてのジョイント位置に合わせた Fit ガイドを作成します（Advanced Skeleton 方式）。',
        '创建精准吸附到第 1 步所有已匹配骨骼位置的适配引导骨架（Advanced Skeleton 工作流）。'),
    'Assigned {} → {}': (
        '지정됨: {} → {}',
        '割り当て: {} → {}',
        '已指定：{} → {}'),
    'Copied AI NameMatcher prompt ({} bones). Paste the JSON answer below.': (
        'AI NameMatcher 프롬프트 복사 완료 (본 {}개). AI의 JSON 답변을 아래에 붙여 넣으세요.',
        'AI NameMatcher プロンプトをコピー完了（ボーン {} 個）。JSON 回答を下に貼り付けてください。',
        '已复制 AI NameMatcher 提示词（{} 个骨骼）。请将 JSON 回答粘贴到下方。'),
    ' · {} not found in scene': (
        ' · 씬에서 {}개 찾을 수 없음',
        ' · シーン内に {} 個見つかりません',
        ' · 场景中未找到 {} 个'),
    'Loaded {} NameMatcher slots{}': (
        'NameMatcher 슬롯 {}개 불러옴{}',
        'NameMatcher スロット {} 個を読み込みました{}',
        '已加载 {} 个 NameMatcher 槽位{}'),
    'Saved NameMatcher preset: {}': (
        'NameMatcher 프리셋 저장 완료: {}',
        'NameMatcher プリセットを保存しました: {}',
        '已保存 NameMatcher 预设：{}'),
    'Fit Guides created: {} joints{} · adjust Left (_L) & Center joints, then Build': (
        'Fit 가이드 생성 완료: {}개 조인트{} · 왼쪽(_L)과 중앙만 맞춘 뒤 빌드하세요',
        'Fit ガイド作成完了: {} ジョイント{} · 左（_L）と中央を調整してビルドしてください',
        '适配引导骨架已创建：{} 个骨骼{} · 调整左侧（_L）与中心后即可构建'),
    'Fit Guides snapped ({} joints) · adjust if needed, then Build': (
        'Fit 가이드 스냅 완료 ({}개 조인트) · 필요 시 미세 조정 후 빌드하세요',
        'Fit ガイドをスナップ完了（{} ジョイント）· 必要なら微調整してビルドしてください',
        '引导骨架已吸附（{} 个骨骼）· 如需微调后即可构建'),
    'Snapped {} Fit Guide joints to matched skeleton · X-Ray ON': (
        '매칭된 스켈레톤에 Fit 가이드 {}개 스냅 완료 · X-Ray 켜짐',
        'マッチ済みスケルトンに Fit ガイド {} 個をスナップ完了 · X-Ray オン',
        '已将 {} 个引导骨骼吸附到匹配的骨架 · X 光显示已开启'),
    'Bound {} mesh(es) to {} deform joints (Dual Quaternion)': (
        '메시 {}개를 디폼 조인트 {}개에 스킨 바인드 완료 (Dual Quaternion)',
        'メッシュ {} 個をデフォームジョイント {} 個にバインド完了（Dual Quaternion）',
        '已将 {} 个网格绑定到 {} 个变形骨骼（双四元数）'),
    'NameMatcher requires at least Root_M and Chest_M to build.': (
        '빌드하려면 NameMatcher에 최소한 Root_M과 Chest_M이 지정되어야 합니다.',
        'ビルドには NameMatcher で少なくとも Root_M と Chest_M が必要です。',
        '构建前 NameMatcher 至少需要指定 Root_M 和 Chest_M。'),
    'Biped built: {} limbs · {} finger FK / {} roll{}{}': (
        '바이페드 빌드 완료: 팔·다리 {}개 · 손가락 FK {} / 롤 {}{}{}',
        'バイペッド構築完了: 手足 {} 箇所 · 指 FK {} / ロール {}{}{}',
        '两足绑定构建完成：{} 个四肢 · {} 个手指 FK / {} 个滚动{}{}'),
    'Selected {} Biped controls': (
        '바이페드 컨트롤러 {}개 선택됨',
        'バイペッドコントローラー {} 個を選択しました',
        '已选中 {} 个两足控制器'),
    'Reset {} Biped controls to bind pose': (
        '바이페드 컨트롤러 {}개를 기본 포즈로 초기화했습니다',
        'バイペッドコントローラー {} 個をバインドポーズにリセットしました',
        '已将 {} 个两足控制器重置为初始姿势'),
    'Ready to edit guides ({} joints restored) · adjust and click Build Biped Rig again': (
        '가이드 편집 준비 완료 (조인트 {}개 복원) · 수정 후 다시 바이페드 빌드를 누르세요',
        'ガイド編集準備完了（{} ジョイント復元）· 調整後に再度ビルドを押してください',
        '已准备编辑引导骨架（恢复 {} 个骨骼）· 调整后再次点击构建即可'),
    'Pick selected joint': (
        '선택 조인트 지정',
        '選択ジョイントを割当',
        '拾取选中骨骼'),
    'Assigns the currently selected Maya joint to the highlighted NameMatcher row.': (
        'Maya 뷰포트에서 현재 선택한 조인트를 NameMatcher의 선택된 행에 바로 지정합니다.',
        'Maya で選択中のジョイントを NameMatcher の選択行に割り当てます。',
        '将 Maya 中当前选中的骨骼指定到 NameMatcher 高亮行。'),
    'Select joint': (
        '조인트 선택',
        'ジョイント選択',
        '选中骨骼'),
    'Selects the matched joint in the Maya viewport.': (
        '해당 행에 매칭된 조인트를 Maya 뷰포트에서 선택합니다.',
        'この行にマッチしたジョイントを Maya ビューポートで選択します。',
        '在 Maya 视口中选中该行匹配的骨骼。'),
    'Clear row': (
        '행 비우기',
        '行をクリア',
        '清除当前行'),
    'Clear all': (
        '전체 비우기',
        'すべてクリア',
        '全部清除'),
    'Toggle Joint X-Ray': (
        '조인트 X-Ray 켜기/끄기',
        'ジョイント X-Ray 切替',
        '切换骨骼 X 光显示'),
    'Shows or hides joints through meshes in the viewport.': (
        '뷰포트에서 메시 안쪽의 조인트가 투시되어 보이도록 켜거나 끕니다.',
        'ビューポートでメッシュ越しのジョイント表示を切り替えます。',
        '切换在视口中透过网格显示骨骼。'),
    'Reset pose (Bind / Zero)': (
        '포즈 초기화 (바인드 / 0)',
        'ポーズをリセット（バインド / 0）',
        '重置姿势（绑定 / 归零）'),
    'Returns all Biped controls, FootRoll and Finger grips to 0 in one Ctrl+Z step.': (
        '모든 바이페드 컨트롤러, 발 롤, 손가락 그립을 Ctrl+Z 1회 단위로 0 초기화합니다.',
        'すべてのバイペッドコントローラー・フットロール・指グリップを 0 に戻します（Ctrl+Z 対応）。',
        '一键将所有两足控制器、脚部滚动与手指握拳归零（支持单次 Ctrl+Z）。'),
    'Show / hide controls': (
        '컨트롤러 표시 / 숨기기',
        'コントローラー表示 / 非表示',
        '显示 / 隐藏控制器'),
    'Rebuild / Edit Guides': (
        '재빌드 / 가이드 편집',
        '再ビルド / ガイド編集',
        '重建 / 编辑引导骨架'),
    'Removes the control rig and restores rest pose so you can tweak Fit Guides and rebuild.': (
        '컨트롤 리그만 제거하고 기본 포즈로 되돌려 Fit 가이드를 수정한 뒤 바로 다시 빌드할 수 있게 합니다.',
        'コントロールリグのみ削除してレストポーズに戻し、Fit ガイドを調整して再ビルドできます。',
        '仅移除控制绑定并恢复初始姿势，方便微调引导骨架后重新构建。'),
    'OK': (
        '완료',
        'OK',
        '完成'),
    'Matched {}/{} slots · Core {}/{}{}': (
        '매칭됨 {}/{} 슬롯 · 필수 코어 {}/{}{}',
        'マッチ {}/{} スロット · 必須コア {}/{}{}',
        '已匹配 {}/{} 槽位 · 必需核心 {}/{}{}'),
    'Matched {}/{} slots · missing required: {}': (
        '{}/{} 슬롯 매칭됨 · 누락된 필수 본: {}',
        '{}/{} スロット一致 · 不足している必須ボーン: {}',
        '已匹配 {}/{} 槽位 · 缺少必需骨骼：{}'),
    "NameMatcher ready ({}/{} slots matched) · click 'Build Biped Rig' to build!": (
        "NameMatcher 준비 완료 ({}/{} 슬롯 매칭) · '바이페드 리그 원클릭 빌드'를 누르세요!",
        'NameMatcher 準備完了（{}/{} スロット一致）· 「バイペッドリグ ワンクリックビルド」を押してください！',
        'NameMatcher 已就绪（已匹配 {}/{} 槽位）· 点击“一键构建两足绑定”即可！'),
    "No valid joint assigned to '{}'.": (
        "'{}' 슬롯에 유효한 조인트가 지정되어 있지 않습니다.",
        "'{}' スロットに有効なジョイントが割り当てられていません。",
        "槽位 '{}' 未指定有效骨骼。"),
    '{} twists': (
        '트위스트 {}개',
        'ツイスト {} 個',
        '{} 个扭转'),
    'Required': (
        '필수',
        '必須',
        '必需'),
    'Optional': (
        '선택',
        '任意',
        '可选'),
    'Fingers L({}) / R({})': (
        '손가락 좌({}) / 우({})',
        '指 左({}) / 右({})',
        '手指 左({}) / 右({})'),
    'Advanced Skeleton-style NameMatcher, Fit Guides, quick skin bind and full Biped rig builder.': (
        'Advanced Skeleton 방식의 NameMatcher, Fit 가이드, 원클릭 스킨 바인드 및 풀 바이페드 리그 빌더.',
        'Advanced Skeleton 方式の NameMatcher・Fit ガイド・クイックスキンバインド・フルバイペッドリグビルダー。',
        'Advanced Skeleton 风格的 NameMatcher、适配引导骨架、一键蒙皮与完整两足绑定生成器。'),
    'Auto-Detect (All Formats)': (
        '자동 감지 (모든 형식 지원)',
        '自動検出（全形式対応）',
        '自动检测（支持所有格式）'),
    'MMD / PMX (Japanese · Romaji)': (
        'MMD / PMX (일본어 · 로마자)',
        'MMD / PMX（日本語・ローマ字）',
        'MMD / PMX（日语 · 罗马音）'),
    'VRM / VRoid (J_Bip_*)': (
        'VRM / VRoid (J_Bip_*)',
        'VRM / VRoid (J_Bip_*)',
        'VRM / VRoid (J_Bip_*)'),
    'Mixamo': (
        'Mixamo',
        'Mixamo',
        'Mixamo'),
    'Unreal Engine (UE4 / UE5)': (
        'Unreal Engine (UE4 / UE5)',
        'Unreal Engine (UE4 / UE5)',
        'Unreal Engine (UE4 / UE5)'),
    'Advanced Skeleton (biped)': (
        'Advanced Skeleton (biped)',
        'Advanced Skeleton (biped)',
        'Advanced Skeleton (biped)'),
    'BONE2CTRL / Standard Maya': (
        'BONE2CTRL / 표준 Maya',
        'BONE2CTRL / 標準 Maya',
        'BONE2CTRL / 标准 Maya'),
    # --- Control Library (Grid Presets) & Anatomical Face Board ---
    'Control Library': (
        '컨트롤러 라이브러리',
        'コントローラーライブラリ',
        '控制器库'),
    'Save your own curve shapes and apply them from a visual preset grid.': (
        '직접 만든 커브 모양을 저장하고 비주얼 프리셋 그리드에서 원클릭으로 적용합니다.',
        '自作のカーブ形状を保存し、ビジュアルプリセットグリッドからワンクリックで適用します。',
        '保存自定义曲线形状，并在可视化预设网格中一键应用。'),
    'Save your favorite custom curve shapes and reuse them anytime from a visual grid.': (
        '자주 쓰는 커스텀 컨트롤러 모양을 저장해 두고 그리드에서 언제든 꺼내 쓰세요.',
        'お気に入りのカスタムコントローラー形状を保存し、グリッドからいつでも再利用できます。',
        '保存常用的自定义控制器形状，随时从网格中调用。'),
    '1. Save selected controller to library': (
        '1. 선택한 컨트롤러 라이브러리에 저장',
        '1. 選択したコントローラーをライブラリに保存',
        '1. 保存所选控制器到库'),
    'Select any NURBS curve controller in Maya (including multi-shape curves) and save it to your persistent grid library.': (
        'Maya에서 NURBS 커브 컨트롤러(복합 셰이프 포함)를 선택해 영구 그리드 라이브러리에 저장합니다.',
        'Maya で任意の NURBS カーブコントローラー（複合シェイプ含む）を選択し、永続グリッドライブラリに保存します。',
        '在 Maya 中选择任意 NURBS 曲线控制器（包括复合形状），并保存到持久化网格库。'),
    'Preset name, e.g. MyStarCtrl': (
        '프리셋 이름 (예: MyStarCtrl)',
        'プリセット名（例: MyStarCtrl）',
        '预设名称（例如 MyStarCtrl）'),
    'Save selected shape': (
        '선택 모양 저장',
        '選択形状を保存',
        '保存所选形状'),
    'Captures all NURBS shapes, color and line width from the selected controller.': (
        '선택한 컨트롤러의 모든 NURBS 셰이프, 색상, 선 두께를 그대로 캡처합니다.',
        '選択したコントローラーのすべての NURBS シェイプ・色・線幅を取り込みます。',
        '捕获所选控制器的所有 NURBS 形状、颜色和线宽。'),
    '2. Controller Preset Grid': (
        '2. 컨트롤러 프리셋 그리드',
        '2. コントローラープリセットグリッド',
        '2. 控制器预设网格'),
    'Click a preset and press Replace / Create below — or double-click any card to apply right away.': (
        '프리셋을 클릭한 뒤 아래 교체 / 생성 버튼을 누르거나, 카드를 더블클릭해 바로 적용하세요.',
        'プリセットをクリックして下の置換 / 作成ボタンを押すか、カードをダブルクリックしてすぐ適用できます。',
        '点击预设并按下方替换 / 创建按钮，或双击任意卡片直接应用。'),
    'Category': (
        '카테고리',
        'カテゴリ',
        '分类'),
    'Search presets…': (
        '프리셋 검색…',
        'プリセットを検索…',
        '搜索预设…'),
    'Body': (
        '바디',
        'ボディ',
        '身体'),
    'Limbs': (
        '팔·다리',
        '手足',
        '四肢'),
    'Icons': (
        '아이콘',
        'アイコン',
        '图标'),
    'Built-in': (
        '기본 제공',
        '組み込み',
        '内置'),
    'Double Circle': (
        '이중 원',
        '二重円',
        '双圆'),
    'Sphere': (
        '구체',
        '球体',
        '球体'),
    'Clavicle Arc': (
        '쇄골 아크',
        '鎖骨アーク',
        '锁骨弧线'),
    'Curved Arrow': (
        '곡선 화살표',
        '曲線矢印',
        '弧形箭头'),
    'Gear': (
        '기어',
        'ギア',
        '齿轮'),
    'Eye Icon': (
        '눈 아이콘',
        '目アイコン',
        '眼睛图标'),
    'Eyebrow': (
        '눈썹',
        '眉',
        '眉毛'),
    'Lips': (
        '입술',
        '唇',
        '嘴唇'),
    'Apply preset color': (
        '프리셋 색상 적용',
        'プリセット色を適用',
        '应用预设颜色'),
    "When replacing a shape, also copy the preset's saved color and line width.": (
        '모양을 교체할 때 프리셋에 저장된 색상과 선 두께도 함께 적용합니다.',
        '形状を置換する際、プリセットに保存された色と線幅も同時に適用します。',
        '替换形状时，同时应用预设保存的颜色和线宽。'),
    'Constrain to selected joint': (
        '선택 조인트에 컨스트레인',
        '選択ジョイントにコンストレイン',
        '约束到所选骨骼'),
    'When creating on a joint, adds an offset group and parentConstraint.': (
        '조인트 위에 생성할 때 오프셋 그룹과 parentConstraint를 자동으로 연결합니다.',
        'ジョイント上に作成する際、オフセットグループと parentConstraint を自動接続します。',
        '在骨骼上创建时，自动添加偏移组和 parentConstraint。'),
    'Auto side color (L/C/R)': (
        '좌/중/우 자동 색상 (L/C/R)',
        '左右自動カラー (L/C/R)',
        '左右自动配色 (L/C/R)'),
    'Colors newly created controls red (left), blue (right), or preset color (center).': (
        '새로 만든 컨트롤러에 왼쪽(빨강), 오른쪽(파랑), 중앙(프리셋 색)을 자동으로 입힙니다.',
        '新規コントローラーに左(赤)・右(青)・中央(プリセット色)を自動で割り当てます。',
        '为新建控制器自动分配左侧(红)、右侧(蓝)或中央(预设颜色)。'),
    'Replace shape on selected': (
        '선택 컨트롤러 모양 교체',
        '選択コントローラーの形状を置換',
        '替换所选控制器形状'),
    'Replaces the curve shape(s) on selected controllers while keeping their constraints, attributes and size.': (
        '선택한 컨트롤러의 컨스트레인·어트리뷰트·크기는 그대로 유지한 채 커브 모양만 교체합니다.',
        '選択コントローラーのコンストレイン・アトリビュート・サイズを維持したままカーブ形状のみ置換します。',
        '保留所选控制器的约束、属性和大小，仅替换其曲线形状。'),
    'Create new control': (
        '새 컨트롤러 생성',
        '新規コントローラー作成',
        '创建新控制器'),
    'Creates a new controller at the selected joint(s)/transform(s), or at the world origin.': (
        '선택한 조인트/트랜스폼 위치(선택 없으면 원점)에 새 컨트롤러를 생성합니다.',
        '選択したジョイント／トランスフォーム位置（未選択時は原点）に新規コントローラーを作成します。',
        '在所选骨骼/变换位置（未选择则在世界原点）创建新控制器。'),
    'Rename custom': (
        '커스텀 이름 변경',
        'カスタム名を変更',
        '重命名自定义'),
    'Delete custom': (
        '커스텀 삭제',
        'カスタムを削除',
        '删除自定义'),
    'Export library (.json)': (
        '라이브러리 내보내기 (.json)',
        'ライブラリを書き出し (.json)',
        '导出库 (.json)'),
    'Import library (.json)': (
        '라이브러리 불러오기 (.json)',
        'ライブラリを読み込み (.json)',
        '导入库 (.json)'),
    'Export custom control library': (
        '커스텀 컨트롤러 라이브러리 내보내기',
        'カスタムコントローラーライブラリを書き出し',
        '导出自定义控制器库'),
    'Import custom control library': (
        '커스텀 컨트롤러 라이브러리 불러오기',
        'カスタムコントローラーライブラリを読み込み',
        '导入自定义控制器库'),
    'Rename preset': (
        '프리셋 이름 변경',
        'プリセット名を変更',
        '重命名预设'),
    'New preset name:': (
        '새 프리셋 이름:',
        '新しいプリセット名:',
        '新预设名称:'),
    '{} presets ({} custom)': (
        '프리셋 {}개 (커스텀 {}개)',
        'プリセット {} 件（カスタム {} 件）',
        '{} 个预设（自定义 {} 个）'),
    'Enter a name for the preset first.': (
        '먼저 프리셋 이름을 입력하세요.',
        '先にプリセット名を入力してください。',
        '请先输入预设名称。'),
    'Enter a valid preset name.': (
        '올바른 프리셋 이름을 입력하세요.',
        '有効なプリセット名を入力してください。',
        '请输入有效的预设名称。'),
    'Select a NURBS curve controller in Maya first.': (
        '먼저 Maya에서 NURBS 커브 컨트롤러를 선택하세요.',
        '先に Maya で NURBS カーブコントローラーを選択してください。',
        '请先在 Maya 中选择一个 NURBS 曲线控制器。'),
    "Selected object '{}' has no NURBS curve shapes.": (
        "선택한 오브젝트 '{}'에 NURBS 커브 셰이프가 없습니다.",
        "選択オブジェクト '{}' に NURBS カーブシェイプがありません。",
        "所选对象 '{}' 没有 NURBS 曲线形状。"),
    "Could not extract any valid CVs from '{}'.": (
        "'{}'에서 유효한 CV 좌표를 추출할 수 없습니다.",
        "'{}' から有効な CV 座標を取得できませんでした。",
        "无法从 '{}' 提取有效的 CV 点。"),
    'Select a controller preset from the grid first.': (
        '먼저 그리드에서 컨트롤러 프리셋을 선택하세요.',
        '先にグリッドからコントローラープリセットを選択してください。',
        '请先在网格中选择一个控制器预设。'),
    'Select one or more NURBS curve controllers to replace their shape.': (
        '모양을 교체할 NURBS 커브 컨트롤러를 하나 이상 선택하세요.',
        '形状を置換する NURBS カーブコントローラーを 1 つ以上選択してください。',
        '请至少选择一个要替换形状的 NURBS 曲线控制器。'),
    'Built-in presets cannot be renamed.': (
        '기본 제공 프리셋은 이름을 변경할 수 없습니다.',
        '組み込みプリセットの名前は変更できません。',
        '内置预设不能重命名。'),
    'Built-in presets cannot be deleted.': (
        '기본 제공 프리셋은 삭제할 수 없습니다.',
        '組み込みプリセットは削除できません。',
        '内置预设不能删除。'),
    'No custom presets saved yet.': (
        '아직 저장된 커스텀 프리셋이 없습니다.',
        '保存されたカスタムプリセットはまだありません。',
        '尚未保存任何自定义预设。'),
    'No valid control presets found in that JSON file.': (
        '해당 JSON 파일에서 유효한 컨트롤러 프리셋을 찾지 못했습니다.',
        'その JSON ファイルに有効なコントローラープリセットが見つかりませんでした。',
        '该 JSON 文件中未找到有效的控制器预设。'),
    "Saved custom preset '{}' to library": (
        "커스텀 프리셋 '{}'을(를) 라이브러리에 저장했습니다",
        "カスタムプリセット '{}' をライブラリに保存しました",
        "已将自定义预设 '{}' 保存到库中"),
    "Updated custom preset '{}'": (
        "커스텀 프리셋 '{}'을(를) 업데이트했습니다",
        "カスタムプリセット '{}' を更新しました",
        "已更新自定义预设 '{}'"),
    "Applied '{}' shape to {} controller(s)": (
        "'{}' 모양을 컨트롤러 {}개에 적용했습니다",
        "'{}' 形状を {} 個のコントローラーに適用しました",
        "已将 '{}' 形状应用到 {} 个控制器"),
    "Created {} '{}' controller(s)": (
        "'{}' 컨트롤러 {}개를 생성했습니다",
        "'{}' コントローラーを {} 個作成しました",
        "已创建 {} 个 '{}' 控制器"),
    "Renamed preset to '{}'": (
        "프리셋 이름을 '{}'(으)로 변경했습니다",
        "プリセット名を '{}' に変更しました",
        "已将预设重命名为 '{}'"),
    "Deleted custom preset '{}'": (
        "커스텀 프리셋 '{}'을(를) 삭제했습니다",
        "カスタムプリセット '{}' を削除しました",
        "已删除自定义预设 '{}'"),
    'Exported {} custom preset(s) to {}': (
        '커스텀 프리셋 {}개를 {}에 내보냈습니다',
        'カスタムプリセット {} 件を {} に書き出しました',
        '已导出 {} 个自定义预设到 {}'),
    'Imported {} custom preset(s)': (
        '커스텀 프리셋 {}개를 불러왔습니다',
        'カスタムプリセット {} 件を読み込みました',
        '已导入 {} 个自定义预设'),
    "An anatomical head-shaped board with sculpted eyebrows, almond eyes, and lips sized to the character's head. Move the yellow knobs to animate.": (
        '캐릭터 머리 크기에 맞춘 해부학적 두상 보드로, 실제 눈썹·아몬드형 눈·입술 모양 위에 배치된 노란 노브를 움직여 표정을 애니메이션합니다.',
        'キャラクターの頭のサイズに合わせた解剖学的フェイスボードです。リアルな眉・アーモンド型の目・唇の上に配置された黄色いノブを動かして表情を付けます。',
        '按角色头部比例打造的解剖学面部控制板，包含真实眉形、杏仁眼和唇形轮廓，拖动黄色旋钮即可制作表情动画。'),
    ' · brow joints {}': (
        ' · 눈썹 조인트 {}개',
        ' · 眉ジョイント {}',
        ' · 眉毛骨骼 {}'),
    # BONE2CTRL Beta v0.0.1
    'Hand IK follows the hips': (
        '손 IK가 허리(Hips)를 따라감',
        '手の IK が腰 (Hips) に追従',
        '手部 IK 跟随腰部 (Hips)'),
    'Foot IK follows the hips': (
        '발 IK가 허리(Hips)를 따라감',
        '足の IK が腰 (Hips) に追従',
        '脚部 IK 跟随腰部 (Hips)'),
    'Adds a FollowHips switch (0..1) to the IK control. You can change or key it at any time.': (
        'IK 컨트롤러에 FollowHips 속성(0~1)이 생깁니다. 빌드 후에도 언제든 바꾸거나 키를 잡을 수 있습니다.',
        'IK コントローラーに FollowHips アトリビュート (0～1) が付きます。ビルド後もいつでも変更・キー設定できます。',
        'IK 控制器上会添加 FollowHips 属性（0～1），生成后可随时修改或设置关键帧。'),
    'Apply to existing rigs': (
        '기존 리그에 적용',
        '既存のリグに適用',
        '应用到现有绑定'),
    'FollowHips applied to {} limb(s)': (
        'FollowHips를 팔다리 {}개에 적용했습니다',
        'FollowHips を {} 本の手足に適用しました',
        '已将 FollowHips 应用到 {} 个肢体'),
})
