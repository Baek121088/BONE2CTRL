"""Bilingual localization (Korean / English) for ApexOverlap UI & messages."""

from __future__ import annotations

from typing import Dict

SUPPORTED_LANGUAGES = ("ko", "en", "ja", "zh")

TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "ko": {
        # Header & Tabs
        "app_subtitle": "① 컨트롤 선택 → ② [라이브 프리뷰] 재생 → ③ [베이크 실행]",
        "btn_dock_sidebar": "사이드바 도킹",
        "btn_undock_float": "창 분리",
        "lang_toggle": "English",
        "tab_basic": "오버랩 · 물리",
        "tab_jiggle": "지글 · 컨트롤",
        "tab_env": "바람 · 충돌",
        "tab_batch": "일괄 · 프리셋",

        # Selection & Chain Info
        "grp_selection": "체인 선택",
        "btn_detect_chain": "자동 감지",
        "btn_use_selected": "선택 순서",
        "btn_select_chain": "선택",
        "btn_clear_chain": "초기화",
        "lbl_chain_empty": "뷰포트에서 꼬리·머리카락 첫 컨트롤러를 선택하세요",
        "lbl_plan": "오버랩 {active}개 ({chain_preview})",
        "lbl_plan_strands": "가닥 {chains}개 · 오버랩 {active}개 ({chain_preview})",
        "lbl_plan_axis": " | 축: {axis}",
        "lbl_plan_fixed": "고정 {count}개: {names}",
        "lbl_plan_skipped": "제외 {count}개: {why}",
        "lbl_plan_partly": "일부 축만 {count}개: {why}",
        "btn_preset_save": "저장",
        "btn_preset_delete": "삭제",
        "preset_custom": "직접 설정",
        "preset_ask_name": "프리셋 이름",
        "tip_preset": "움직임 설정만 바꿉니다. 베이크 대상, 충돌체, 바람 화살표는 그대로 둡니다.",
        "chk_lead_in": "시작 전 움직임 이어받기",
        "tip_lead_in": "범위 앞의 움직임을 먼저 계산해, 첫 프레임이 멈춘 자세에서 시작하지 않게 합니다.",
        "peak_move": "이동 {value:.2f}",
        "status_no_motion": "베이크했지만 움직임이 없습니다. 몸이나 부모 컨트롤러에 애니메이션이 있는지, 강도가 0이 아닌지 확인하세요.",
        "status_stacked": "직접 고친 키 위에 오버랩이 더해졌습니다",
        "chk_auto_hierarchy": "하위 계층 자동 확장",
        "chk_detect_branches": "갈라지는 가닥 모두 감지 (치마·여러 가닥)",
        "tip_detect_branches": "치마처럼 한 루트 아래 여러 가닥이 있으면 모든 가닥을 한 번에 잡습니다. 공통 루트는 자동으로 고정됩니다. 끄면 예전처럼 한 가닥만 따라갑니다.",
        "chk_skip_root": "첫 번째 컨트롤러 무시 (1번 고정, 2번부터 적용)",

        # Friendly Mode Selector
        "mode_overlap": "오버랩 모드",
        "mode_physics": "물리 (Physics)",
        "mode_offset": "키 오프셋 · 속성 스프링",
        "mode_overlap_desc": "안정적이고 빠른 팔로우스루. 카툰·고속 액션에서도 절대 터지지 않습니다.",
        "mode_physics_desc": "실제 탄성·무게·중력·바람·충돌을 시뮬레이션합니다 (꼬리·머리카락·망토).",
        "mode_offset_desc": "기존 키프레임 타이밍을 지연(Stagger)시키거나 임의 속성에 스프링을 적용합니다.",
        "lbl_physics_engine": "물리 방식",
        "phys_spring": "탄성 스프링 (Spring — 반동·무게감)",
        "phys_verlet": "천·꼬리 물리 + 충돌 (Verlet PBD)",
        "lbl_preset_quick": "빠른 프리셋",

        # Core Sliders & Tooltips
        "lbl_amplitude": "강도 (Strength)",
        "tip_amplitude": "오버랩/물리 출렁임의 전체 크기를 조절합니다.",
        "lbl_softness": "부드러움 / 지연",
        "tip_softness": "값을 높일수록 더 느긋하고 부드럽게 뒤따라옵니다.",
        "lbl_stiffness": "탄성 / 강성",
        "tip_stiffness": "값이 높을수록 원래 포즈를 강하게 유지하고 빠르게 복원됩니다.",
        "lbl_damping": "감쇠 / 무게",
        "tip_damping": "값이 낮을수록 오래 출렁이고, 높을수록 금방 안정됩니다.",
        "lbl_inertia": "반동 / 오버슈트",
        "tip_inertia": "움직임이 멈출 때 관성으로 더 튕겨 나가는 정도입니다.",
        "lbl_twist_scale": "트위스트 지연",
        "tip_twist_scale": "본 축을 중심으로 비틀리는(Twist) 지연 강도입니다.",
        "lbl_stretch": "스쿼시 & 스트레치",
        "tip_stretch": "빠르게 움직일 때 부피를 유지하며 늘어나는 효과입니다.",
        "lbl_cone_limit": "최대 꺾임 각도 (°)",
        "tip_cone_limit": "각 관절이 원래 포즈에서 꺾일 수 있는 최대 각도를 제한합니다.",
        "lbl_teleport_guard": "텔레포트 가드",
        "tip_teleport_guard": "카메라 컷이나 순간이동 시 물리 폭발을 자동 차단하는 임계 거리입니다.",
        "lbl_substeps": "물리 서브스텝",
        "tip_substeps": "프레임당 물리 계산 분할 횟수입니다. 높을수록 정밀합니다.",
        "chk_overlap_rot": "회전",
        "chk_overlap_trans": "이동",
        "chk_adaptive_scale": "캐릭터 크기 자동 보정",
        "lbl_aim_override": "Aim 축 지정",
        "lbl_axis_scale": "축별 강도 (X,Y,Z)",
        "chk_quick_floor": "바닥 충돌 켜기 ({up}=0)",

        # Surface Jiggle / Fake Muscle / Aux Control Tab (Clean-Room Overlap Helper+)
        "grp_jiggle_create": "컨트롤 생성 (메시 지글 · 보조)",
        "jiggle_desc": "스킨 메시의 버텍스/페이스를 선택해 생성하면 무순환 uvPin + 클러스터로 근육·뱃살·옷자락 지글을 만듭니다.",
        "lbl_jiggle_name": "이름",
        "lbl_jiggle_shape": "모양",
        "lbl_jiggle_size": "크기",
        "lbl_falloff_mode": "감쇠",
        "falloff_surface": "Surface (표면)",
        "falloff_volume": "Volume (3D)",
        "lbl_falloff_curve": "커브",
        "curve_spline": "Spline",
        "curve_smooth": "Smooth",
        "curve_linear": "Linear",
        "curve_none": "None",
        "lbl_falloff_radius": "반경",
        "chk_jiggle_world_orient": "월드 축 정렬 (Orient to World)",
        "chk_jiggle_soft_sel": "Maya Soft Selection 사용",
        "btn_create_surface_jiggle": "메시 지글 생성",
        "btn_create_aux_ctrl": "보조 컨트롤 (Aux)",
        "grp_jiggle_manage": "웨이트 · 편집 · 베이크",
        "btn_jiggle_paint": "Paint",
        "btn_jiggle_remove": "Remove",
        "btn_jiggle_smooth": "Smooth",
        "tip_jiggle_brush_settings": "Maya 브러시 툴 설정(Tool Settings) 열기",
        "btn_jiggle_recalc": "반경 재계산",
        "btn_jiggle_update_shape": "모양·크기 적용",
        "btn_jiggle_toggle_world": "월드 정렬 전환",
        "btn_jiggle_sim_bake": "선택 지글 스프링 베이크",
        "btn_aux_bake_rig": "보조→원본 베이크",
        "btn_jiggle_delete": "삭제",
        "btn_jiggle_refresh": "새로고침",
        "status_jiggle_created": "지글 컨트롤러 생성 완료: {name} (사이클 0 · uvPin 연결됨)",
        "status_aux_created": "보조 컨트롤러 생성 완료: {name}",
        "status_jiggle_weights": "웨이트 업데이트 완료 ({count}개 버텍스 영향)",
        "status_aux_baked": "보조 모션을 원본 리그({target})에 베이크하고 정리했습니다.",

        # Collapsible Advanced & Ramp
        "grp_advanced": "세부 설정 (고급 · 감쇠 커브)",
        "lbl_ramp_title": "체인 감쇠 커브 (루트 0.0 → 끝 1.0)",
        "ramp_hint": "클릭: 추가 · 드래그: 이동 · 우클릭: 삭제",
        "ramp_ease_in": "Ease-In",
        "ramp_linear_up": "선형",
        "ramp_s_curve": "S-커브",
        "ramp_tip_heavy": "끝 강조",
        "ramp_bell": "중앙",
        "ramp_uniform": "균일",

        # Wind & Gravity & Colliders
        "grp_gravity_wind": "중력 && 3D 바람(Wind)",
        "lbl_gravity": "중력 세기",
        "tip_gravity": "아래(-{up}) 방향으로 잡아당기는 무게감입니다.",
        "lbl_wind_strength": "바람 세기",
        "tip_wind_strength": "바람이 체인을 밀어내는 세기입니다.",
        "lbl_wind_freq": "바람 진동수",
        "tip_wind_freq": "바람이 일렁이는 속도(주파수)입니다.",
        "lbl_wind_turbulence": "난류 / 돌풍",
        "tip_wind_turbulence": "불규칙하게 흔들리는 돌풍 강도입니다.",
        "lbl_wind_dir": "바람 방향 (X,Y,Z)",
        "btn_create_wind_rig": "3D Wind 화살표 생성",
        "btn_link_wind_rig": "선택 화살표 연결",
        "lbl_wind_rig_none": "Wind 화살표 미연결 (수동 방향 사용)",
        "lbl_wind_rig_linked": "연결됨: {name}",

        "grp_colliders": "충돌체 (Colliders — 물리 Verlet 모드)",
        "chk_floor_enable": "바닥 평면 충돌 활성화",
        "lbl_floor_height": "바닥 {up}",
        "lbl_collider_radius": "충돌 반경",
        "lbl_collider_friction": "표면 마찰",
        "btn_add_sphere": "+ 구",
        "btn_add_capsule": "+ 캡슐",
        "btn_add_mesh": "+ 선택 메시",
        "btn_remove_collider": "선택 충돌체 삭제",

        # Attribute Spring & Key Stagger
        "grp_stagger": "키프레임 시간 오프셋 (Stagger)",
        "stagger_desc": "체인의 기존 애니메이션 키를 루트→끝 순서로 프레임 지연시킵니다.",
        "lbl_stagger_frames": "관절당 지연(f)",
        "lbl_stagger_amp": "진폭 배율",
        "chk_stagger_loop": "루프 범위 내 래핑",
        "btn_apply_stagger": "키 오프셋 적용",
        "grp_attr_spring": "임의 속성 스프링 (Channel Box)",
        "attr_desc": "Channel Box에서 선택한 속성(블렌드셰이프·커스텀 슬라이더 등)에 스프링 반동을 베이크합니다.",
        "btn_bake_attr_spring": "선택 속성에 스프링 베이크",

        # Multi-Chain Batch & Presets
        "grp_batch": "멀티 체인 일괄 베이크 (씬 저장)",
        "batch_desc": "머리카락·꼬리·망토·귀 등 여러 체인을 저장해 원클릭으로 한 번에 베이크합니다.",
        "lbl_chain_name": "이름",
        "btn_save_chain": "현재 저장",
        "btn_load_chain": "불러오기",
        "btn_delete_chain": "삭제",
        "btn_batch_bake": "체크된 체인 일괄 베이크",
        "btn_refresh_chains": "새로고침",

        "grp_presets_lib": "프리셋 라이브러리",
        "btn_apply_preset": "적용",
        "btn_save_user_preset": "현재 설정 저장",
        "btn_delete_user_preset": "삭제",
        "btn_export_presets": "내보내기",
        "btn_import_presets": "가져오기",

        # Timeline, Loop & Baking
        "grp_bake": "베이크 설정",
        "grp_bake_adv": "베이크 고급 옵션 (Euler 필터 · 키 리덕션)",
        "lbl_frame_range": "범위",
        "btn_sync_range": "동기화",
        "chk_loop_mode": "무결점 루프 (Cycle)",
        "lbl_preroll": "프리롤",
        "lbl_bake_target": "대상",
        "target_new_override": "새 AnimLayer (Override)",
        "target_new_additive": "새 AnimLayer (Additive)",
        "target_active_layer": "현재 활성 AnimLayer",
        "target_base": "기본 타임라인 (Base)",
        "chk_euler_filter": "연속 Euler 필터 자동 적용",
        "chk_create_set": "Selection Set 생성",
        "chk_smart_simplify": "스마트 키 리덕션 (RDP)",
        "lbl_simplify_tol": "허용 오차",

        # Action Bar
        "btn_live_preview_on": "라이브 프리뷰 ON",
        "btn_live_preview_off": "라이브 프리뷰 종료",
        "btn_bake": "베이크 실행",
        "btn_undo_bake": "실행 취소",
        "status_ready": "준비 완료 — Maya Native Engine",
        "status_preview_active": "실시간 라이브 프리뷰 활성 (재생 중 슬라이더 조절 가능)",
        "status_baking": "시뮬레이션 및 베이크 진행 중...",
        "status_done": "완료: {count}개 베이크됨 (최대 {peak} · {elapsed:.2f}초) — Ctrl+Z로 취소",
        "status_docked": "Maya 우측 사이드바에 도킹되었습니다.",
        "status_floated": "독립 창으로 분리되었습니다.",
        "err_no_chain": "뷰포트에서 체인 컨트롤러를 선택한 뒤 다시 눌러주세요.",
        "err_no_maya": "Maya 환경 내부에서만 실행 가능한 작업입니다.",
    },
    "en": {
        # Header & Tabs
        "app_subtitle": "① Select chain → ② [Live Preview] & Play → ③ [Bake]",
        "btn_dock_sidebar": "Dock",
        "btn_undock_float": "Float",
        "lang_toggle": "日本語",
        "tab_basic": "Overlap",
        "tab_jiggle": "Controls",
        "tab_env": "Wind",
        "tab_batch": "Batch",

        # Selection & Chain Info
        "grp_selection": "Chain Selection",
        "btn_detect_chain": "Auto Detect",
        "btn_use_selected": "Sel Order",
        "btn_select_chain": "Select",
        "btn_clear_chain": "Clear",
        "lbl_chain_empty": "Select the 1st controller of a tail/hair/cape in viewport",
        "lbl_plan": "Overlap on {active} ({chain_preview})",
        "lbl_plan_strands": "{chains} strands · overlap on {active} ({chain_preview})",
        "lbl_plan_axis": " | Aim: {axis}",
        "lbl_plan_fixed": "Fixed {count}: {names}",
        "lbl_plan_skipped": "Left out {count}: {why}",
        "lbl_plan_partly": "Some axes only {count}: {why}",
        "btn_preset_save": "Save",
        "btn_preset_delete": "Delete",
        "preset_custom": "Custom",
        "preset_ask_name": "Preset name",
        "tip_preset": "Changes the motion only. Bake target, colliders and the wind arrow stay.",
        "chk_lead_in": "Carry motion into the start",
        "tip_lead_in": "Plays the motion before the range first, so the first frame does not start from rest.",
        "peak_move": "move {value:.2f}",
        "status_no_motion": "Baked, but nothing moves. Check that the body or a parent control is animated and Strength is not 0.",
        "status_stacked": "added on top of keys you edited",
        "chk_auto_hierarchy": "Auto-expand hierarchy",
        "chk_detect_branches": "Detect every branch (skirts, multi-strand)",
        "tip_detect_branches": "When several strands hang under one root (like a skirt), capture all of them at once. The shared root is locked automatically. Turn off to follow a single strand as before.",
        "chk_skip_root": "Ignore 1st controller (lock #1, apply from #2)",

        # Friendly Mode Selector
        "mode_overlap": "Overlap",
        "mode_physics": "Physics",
        "mode_offset": "Key Offset && Attr Spring",
        "mode_overlap_desc": "Fast, stable follow-through. Explosion-proof even on snappy cartoon motion.",
        "mode_physics_desc": "Real weight, bounce, gravity, wind & collisions (hair, tails, capes).",
        "mode_offset_desc": "Stagger existing keyframes down the chain or spring Channel Box attributes.",
        "lbl_physics_engine": "Physics Type",
        "phys_spring": "Elastic Spring (Bounce & Weight)",
        "phys_verlet": "Cloth/Tail Chain + Colliders (Verlet)",
        "lbl_preset_quick": "Quick Preset",

        # Core Sliders & Tooltips
        "lbl_amplitude": "Strength",
        "tip_amplitude": "Overall intensity of overlapping / physical motion.",
        "lbl_softness": "Lag / Softness",
        "tip_softness": "Higher values follow more slowly and softly.",
        "lbl_stiffness": "Stiffness",
        "tip_stiffness": "Higher values hug the keyed pose tighter and snap back faster.",
        "lbl_damping": "Damping",
        "tip_damping": "Lower values bounce longer; higher values settle quickly.",
        "lbl_inertia": "Overshoot",
        "tip_inertia": "Momentum overshoot when primary motion stops.",
        "lbl_twist_scale": "Twist Lag",
        "tip_twist_scale": "Secondary twist lag around the bone aim axis.",
        "lbl_stretch": "Squash & Stretch",
        "tip_stretch": "Volume-preserving stretch along rapid motion.",
        "lbl_cone_limit": "Max Angle (°)",
        "tip_cone_limit": "Maximum bend angle allowed from the keyed pose.",
        "lbl_teleport_guard": "Teleport Guard",
        "tip_teleport_guard": "Auto-resets velocity on camera cuts or huge frame jumps.",
        "lbl_substeps": "Substeps",
        "tip_substeps": "Physics integration substeps per frame.",
        "chk_overlap_rot": "Rotate",
        "chk_overlap_trans": "Trans",
        "chk_adaptive_scale": "Adaptive character scale",
        "lbl_aim_override": "Aim Axis",
        "lbl_axis_scale": "Axis Scale (X,Y,Z)",
        "chk_quick_floor": "Enable Floor Collision ({up}=0)",

        # Surface Jiggle / Fake Muscle / Aux Control Tab
        "grp_jiggle_create": "Create Control (Surface / Aux)",
        "jiggle_desc": "Select vertices/faces on any skinned mesh to attach a cycle-free uvPin + cluster jiggle control.",
        "lbl_jiggle_name": "Name",
        "lbl_jiggle_shape": "Shape",
        "lbl_jiggle_size": "Size",
        "lbl_falloff_mode": "Falloff",
        "falloff_surface": "Surface",
        "falloff_volume": "Volume",
        "lbl_falloff_curve": "Curve",
        "curve_spline": "Spline",
        "curve_smooth": "Smooth",
        "curve_linear": "Linear",
        "curve_none": "None",
        "lbl_falloff_radius": "Radius",
        "chk_jiggle_world_orient": "Orient to World Space",
        "chk_jiggle_soft_sel": "Use Maya Soft Selection",
        "btn_create_surface_jiggle": "Create Surface Jiggle",
        "btn_create_aux_ctrl": "Create Aux Control",
        "grp_jiggle_manage": "Weights · Edit · Bake",
        "btn_jiggle_paint": "Paint",
        "btn_jiggle_remove": "Remove",
        "btn_jiggle_smooth": "Smooth",
        "tip_jiggle_brush_settings": "Open Maya Artisan Brush Tool Settings",
        "btn_jiggle_recalc": "Recalc",
        "btn_jiggle_update_shape": "Update Shape",
        "btn_jiggle_toggle_world": "Toggle World",
        "btn_jiggle_sim_bake": "Bake Jiggle Spring",
        "btn_aux_bake_rig": "Bake Aux → Rig",
        "btn_jiggle_delete": "Delete",
        "btn_jiggle_refresh": "Refresh",
        "status_jiggle_created": "Created Surface Jiggle: {name} (0 cycles · uvPin bound)",
        "status_aux_created": "Created Aux Control: {name}",
        "status_jiggle_weights": "Updated weights ({count} vertices influenced)",
        "status_aux_baked": "Baked Aux motion back to original rig ({target}) and cleaned up.",

        # Collapsible Advanced & Ramp
        "grp_advanced": "Advanced Settings && Falloff Curve",
        "lbl_ramp_title": "Chain Falloff Ramp (Root 0.0 → Tip 1.0)",
        "ramp_hint": "Click: Add · Drag: Move · Right-Click: Delete",
        "ramp_ease_in": "Ease-In",
        "ramp_linear_up": "Linear",
        "ramp_s_curve": "S-Curve",
        "ramp_tip_heavy": "Tip Heavy",
        "ramp_bell": "Bell",
        "ramp_uniform": "Uniform",

        # Wind & Gravity & Colliders
        "grp_gravity_wind": "Gravity && 3D Wind",
        "lbl_gravity": "Gravity",
        "tip_gravity": "Downward (-{up}) gravity pull.",
        "lbl_wind_strength": "Wind Strength",
        "tip_wind_strength": "Force of wind pushing the chain.",
        "lbl_wind_freq": "Wind Freq",
        "tip_wind_freq": "Oscillation frequency of gusts.",
        "lbl_wind_turbulence": "Turbulence",
        "tip_wind_turbulence": "Random lateral gust intensity.",
        "lbl_wind_dir": "Wind Dir (X,Y,Z)",
        "btn_create_wind_rig": "Create 3D Wind Arrow",
        "btn_link_wind_rig": "Link Selected",
        "lbl_wind_rig_none": "No Wind Arrow linked (manual direction)",
        "lbl_wind_rig_linked": "Linked: {name}",

        "grp_colliders": "Colliders (Verlet Physics Mode)",
        "chk_floor_enable": "Enable Floor Plane",
        "lbl_floor_height": "Floor {up}",
        "lbl_collider_radius": "Radius",
        "lbl_collider_friction": "Friction",
        "btn_add_sphere": "+ Sphere",
        "btn_add_capsule": "+ Capsule",
        "btn_add_mesh": "+ Mesh",
        "btn_remove_collider": "Remove Selected",

        # Attribute Spring & Key Stagger
        "grp_stagger": "Keyframe Time Offset (Stagger)",
        "stagger_desc": "Progressively delay existing curves down the chain from Root to Tip.",
        "lbl_stagger_frames": "Offset / Joint",
        "lbl_stagger_amp": "Amp Scale",
        "chk_stagger_loop": "Seamless loop wrap",
        "btn_apply_stagger": "Apply Key Offset",
        "grp_attr_spring": "Attribute Spring (Channel Box)",
        "attr_desc": "Bake 2nd-order spring bounce to Channel Box selected attributes.",
        "btn_bake_attr_spring": "Bake Attribute Spring",

        # Multi-Chain Batch & Presets
        "grp_batch": "Multi-Chain Batch Bake (Scene)",
        "batch_desc": "Store multiple chains (hair, tail, cape, ears) and batch-bake in one click.",
        "lbl_chain_name": "Name",
        "btn_save_chain": "Save",
        "btn_load_chain": "Load",
        "btn_delete_chain": "Delete",
        "btn_batch_bake": "Batch Bake Checked Chains",
        "btn_refresh_chains": "Refresh",

        "grp_presets_lib": "Preset Library",
        "btn_apply_preset": "Apply",
        "btn_save_user_preset": "Save Current",
        "btn_delete_user_preset": "Delete",
        "btn_export_presets": "Export",
        "btn_import_presets": "Import",

        # Timeline, Loop & Baking
        "grp_bake": "Bake Options",
        "grp_bake_adv": "Advanced Bake (Euler Filter · Key Reduction)",
        "lbl_frame_range": "Range",
        "btn_sync_range": "Sync",
        "chk_loop_mode": "Seamless Loop",
        "lbl_preroll": "Pre-Roll",
        "lbl_bake_target": "Target",
        "target_new_override": "New AnimLayer (Override)",
        "target_new_additive": "New AnimLayer (Additive)",
        "target_active_layer": "Active AnimLayer",
        "target_base": "Base Animation",
        "chk_euler_filter": "Auto Continuous Euler Filter",
        "chk_create_set": "Create Selection Set",
        "chk_smart_simplify": "Smart Key Reduction (RDP)",
        "lbl_simplify_tol": "Tolerance",

        # Action Bar
        "btn_live_preview_on": "Live Preview ON",
        "btn_live_preview_off": "Stop Preview",
        "btn_bake": "Bake",
        "btn_undo_bake": "Undo",
        "status_ready": "Ready — Maya Native Engine",
        "status_preview_active": "Live Preview Active (adjust sliders while playing)",
        "status_baking": "Simulating & baking...",
        "status_done": "Done: baked {count} (peak {peak} · {elapsed:.2f}s) — Ctrl+Z to undo",
        "status_docked": "Docked to Maya right sidebar.",
        "status_floated": "Undocked as floating window.",
        "err_no_chain": "Please select a chain controller in viewport first.",
        "err_no_maya": "This operation requires an active Maya session.",
    },
}


try:  # Japanese / Chinese tables live in a separate module.
    from .i18n_cjk import JA as _JA, ZH as _ZH
    TRANSLATIONS["ja"] = _JA
    TRANSLATIONS["zh"] = _ZH
except Exception:  # pragma: no cover
    pass


_CURRENT = {"lang": "ko"}


def msg(ko: str, en: str, ja: str, zh: str, **kwargs) -> str:
    """Pick a message in the current UI language (used by core modules)."""
    text = {"ko": ko, "en": en, "ja": ja, "zh": zh}.get(_CURRENT["lang"], en)
    return text.format(**kwargs) if kwargs else text


class Translator:
    """Lightweight runtime language switcher."""

    def __init__(self, lang: str = "ko") -> None:
        self._lang = lang if lang in SUPPORTED_LANGUAGES else "ko"
        _CURRENT["lang"] = self._lang

    @property
    def lang(self) -> str:
        return self._lang

    @lang.setter
    def lang(self, value: str) -> None:
        if value in SUPPORTED_LANGUAGES:
            self._lang = value
            _CURRENT["lang"] = value

    def toggle(self) -> str:
        order = SUPPORTED_LANGUAGES
        i = order.index(self._lang) if self._lang in order else 0
        self._lang = order[(i + 1) % len(order)]
        _CURRENT["lang"] = self._lang
        return self._lang

    def tr(self, key: str, **kwargs) -> str:
        table = TRANSLATIONS.get(self._lang, TRANSLATIONS["en"])
        text = table.get(key, TRANSLATIONS["en"].get(key, key))
        if kwargs:
            try:
                return text.format(**kwargs)
            except (KeyError, ValueError):
                return text
        return text
