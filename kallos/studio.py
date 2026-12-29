"""Small, modeless task panels. No persistent Maya callbacks."""

import hashlib
import json
from pathlib import Path

from maya import cmds as c
from .qt_compat import (
    QtCore as Q,
    QtGui as G,
    QtWidgets as W,
    amp,
    event_global_pos,
    qt_enum,
    wrapInstance,
)

from . import character, ui_scale
from . import expressions as e
from . import facial_ai as ai
from . import finger_roll, quick_rig, squash_stretch
from . import motion as m
from .i18n import language
from .ui_undo import UndoChunk


def tr(ko, en):
    return ko if language() == "ko" else en


def selected():
    nodes = c.ls(sl=True, l=True, type="transform") or []
    if len(nodes) != 1:
        raise ValueError(tr("대상을 하나 선택하세요", "Select one transform"))
    return nodes[0]


def combo(items):
    w = W.QComboBox()
    w.addItems(list(items))
    w.setSizeAdjustPolicy(qt_enum(W.QComboBox, "SizeAdjustPolicy", "AdjustToMinimumContentsLengthWithIcon"))
    w.setMinimumContentsLength(6)
    return w


def spin(v, lo=0, hi=1):
    w = W.QDoubleSpinBox()
    w.setRange(lo, hi)
    w.setDecimals(3)
    w.setSingleStep(0.05 if hi <= 2 else 1)
    w.setValue(v)
    return w


def line(*items):
    l = W.QHBoxLayout()
    for x in items:
        if isinstance(x, str):
            l.addWidget(W.QLabel(x))
        else:
            l.addWidget(x, 1)
    return l


def show(owner, section):
    old = getattr(owner, "studio", None)
    if old:
        old.close()
    with ui_scale.raw():
        d = Panel(owner, section)
    ui_scale.dialog(d)
    owner.studio = d
    d.show()


class Panel(W.QDialog):
    def __init__(self, owner, section):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle("BONE2CTRL   /   " + section)
        self.resize(478, 490)
        self.setMinimumWidth(395)
        root = W.QVBoxLayout(self)
        self.tabs = W.QTabWidget()
        root.addWidget(self.tabs)
        self.status = W.QLabel("")
        self.status.setWordWrap(True)
        root.addWidget(self.status)
        self.preview = None
        self.setAttribute(qt_enum(Q.Qt, "WidgetAttribute", "WA_DeleteOnClose"))
        self.finished.connect(lambda *_: setattr(owner, "studio", None))
        getattr(self, section)()
        self.finished.connect(lambda *_: self.restore())
        self.tabs.currentChanged.connect(lambda *_: self.restore())

    def page(self, title):
        area = W.QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(qt_enum(W.QFrame, "Shape", "NoFrame"))
        widget = W.QWidget()
        area.setWidget(widget)
        form = W.QVBoxLayout(widget)
        form.setAlignment(qt_enum(Q.Qt, "AlignmentFlag", "AlignTop"))
        form.setSpacing(9)
        self.tabs.addTab(area, amp(title))
        return form

    def run(self, fn):
        try:
            with UndoChunk("BONE2CTRL " + self.windowTitle()):
                result = fn()
            self.status.setText(result if isinstance(result, str) else tr("완료", "Done"))
        except Exception as exc:
            self.status.setText(str(exc))
            c.warning(str(exc))

    def btn(self, text, fn):
        w = W.QPushButton(amp(text))
        w.setAutoDefault(False)
        w.setMinimumHeight(29)
        w.clicked.connect(lambda *_: self.run(fn))
        return w

    def fields(self, layout, node, attrs):
        fields = {}
        for name in attrs:
            p = node + "." + name
            if not c.objExists(p):
                continue
            low = (
                c.attributeQuery(name, node=node, minimum=True)
                if c.attributeQuery(name, node=node, minExists=True)
                else [-360]
            )
            high = (
                c.attributeQuery(name, node=node, maximum=True)
                if c.attributeQuery(name, node=node, maxExists=True)
                else [360]
            )
            w = spin(c.getAttr(p), low[0], high[0])
            fields[name] = w
            if not c.getAttr(p, settable=True):
                driver, scale = e.face._resolve_writable_driver(node, name)
                w.editingFinished.connect(
                    lambda p=driver, w=w, s=scale: self.run(lambda: c.setAttr(p, w.value() * s))
                )
            else:
                w.editingFinished.connect(lambda p=p, w=w: self.run(lambda: c.setAttr(p, w.value())))
            layout.addLayout(line(name, w))
        return fields

    def IK(self):
        sw = self.owner._current_switch()
        ik, pv = [m.meta(sw, k) for k in ("rtIkCtrl", "rtPvCtrl")]
        self.setWindowTitle("BONE2CTRL   /   " + sw.split("|")[-1])
        f = self.page(tr("전환", "Match"))
        mode = combo(["Match", "Switch", "Switch + Key"])
        mode.setCurrentIndex(2)
        f.addWidget(mode)

        def match(to):
            report = m.match(sw, to, mode.currentText())
            self.owner._on_fkik_combo_changed()
            self.owner._sync_ballroll_sliders()
            return report

        f.addLayout(line(self.btn("→ FK", lambda: match(False)), self.btn("→ IK", lambda: match(True))))
        f.addSpacing(14)
        target = combo(["IK", "Pole Vector"])
        where = combo(["World", "Main", "Chest", "Head", "Hips", "Hand / Foot", "Custom", "Original"])
        f.addLayout(line(target, where))

        def change():
            name = where.currentText()
            obj = ik if target.currentIndex() == 0 else pv
            patterns = {
                "Main": "*Main_ctrl",
                "Chest": "*Chest_IK_ctrl",
                "Head": "*Head_ctrl",
                "Hips": "*Hips_ctrl",
            }
            ref = None
            if name in patterns:
                ref = m.long(patterns[name])
            elif name == "Hand / Foot":
                ref = ik
            elif name == "Custom":
                ref = selected()
            m.switch_space(obj, ref, original=name == "Original")

        f.addWidget(self.btn("Switch Space + Match + Key", change))
        f.addWidget(
            W.QLabel(
                tr("Custom은 뷰포트에서 대상을 선택한 후 적용합니다.", "Custom uses the selected transform.")
            )
        )
        f = self.page(tr("무릎 · 팔꿈치", "Pole"))
        self.fields(f, pv, ["Follow", "KneeGuard", "PoleTwist", "UpperTwist", "LowerTwist", "Pin", "PoleDistance"])
        axis = combo(["Auto", "+Z", "-Z", "+X", "-X", "+Y", "-Y"])
        f.addWidget(axis)

        def pole():
            pts = [m.pos(n) for n in m.meta(sw, "rtBindJoints").split(",")[:3]]
            a = axis.currentText()
            hint = None if a == "Auto" else [(-1 if a[0] == "-" else 1) * int(a[1] == x) for x in "XYZ"]
            c.xform(pv, ws=True, t=m.pole(sw, pts, False, hint))

        f.addWidget(self.btn("Reset Pole", pole))
        f = self.page("Soft IK")
        if not c.objExists(ik + ".Softness"):

            def enable():
                squash_stretch.add_limb_squash_stretch(sw)
                show(self.owner, "IK")

            f.addWidget(self.btn(tr("스트레치 및 Pin 활성화", "Enable stretch and Pin"), enable))
        else:
            self.fields(f, ik, ["Softness", "AutoStretch", "StretchMax", "UpperLength", "LowerLength"])
            self.fields(f, sw, ["VolumeKeep"])

    def guides(self, f, owner, opposite, part=None):
        def create():
            m.make_guides(owner, part)

        f.addWidget(self.btn(tr("가이드 생성 · 선택", "Create / select guides"), create))
        f.addWidget(
            W.QLabel(
                tr(
                    "뷰포트에서 가이드를 이동하세요. Ball의 높이는 유지됩니다.",
                    "Move guides in the viewport. Ground keeps Ball height.",
                )
            )
        )
        ground = spin(0, -10000, 10000)
        f.addLayout(
            line(
                "Y",
                ground,
                self.btn("Ground", lambda: m.guide_action(owner, "Ground", height=ground.value())),
            )
        )

        def mirror():
            other = opposite()
            if part:
                m.make_guides(other["end"], other)
                other = other["end"]
            m.guide_action(owner, "Mirror", other)

        f.addLayout(
            line(
                self.btn("Mirror X", mirror),
                self.btn("Reset", lambda: m.guide_action(owner, "Reset")),
                self.btn("Discard", lambda: m.guide_action(owner, "Discard")),
            )
        )
        if not part:
            f.addWidget(self.btn(tr("피벗에 적용", "Apply to pivots"), lambda: m.apply_guides(owner)))
        else:
            f.addWidget(
                W.QLabel(
                    tr("가이드는 다음 다리 리그 생성 시 적용됩니다.", "Guides apply at the next leg build.")
                )
            )

    def Quick(self):
        det = quick_rig.detect_quick_rig()
        self.owner._qr_update_detection_ui(det)
        f = self.page(tr("진단", "Diagnostics"))
        report = W.QPlainTextEdit(self.owner.qr_report_edit.toPlainText())
        report.setReadOnly(True)
        f.addWidget(report, 1)
        f.addWidget(
            self.btn(tr("전체 리그 생성", "Build rig"), lambda: (self.owner._qr_build_all(), self.close()))
        )
        for side, leg in det["legs"].items():
            if leg:
                self.guides(
                    self.page("Foot " + side),
                    leg["end"],
                    lambda s=side: det["legs"]["R" if s == "L" else "L"],
                    leg,
                )

    def Foot(self):
        n = self.owner.br_combo.currentData()
        if not n or not c.objExists(n):
            raise ValueError("Select a foot first.")
        self.setWindowTitle("BONE2CTRL   /   " + n.split("|")[-1])
        f = self.page(tr("접지", "Lock"))
        lock = combo(["Full", "Heel", "Ball", "ToeTip"])
        ref = combo(["World", "Custom"])
        f.addLayout(line(lock, ref))
        f.addLayout(
            line(
                self.btn(
                    "Lock + Key",
                    lambda: m.switch_space(n, selected() if ref.currentIndex() else None, lock.currentText()),
                ),
                self.btn("Unlock + Key", lambda: m.switch_space(n, original=True)),
            )
        )

        def other():
            feet = [x["node"] for x in m.limb.list_ball_roll_controls() if m.long(x["node"]) != m.long(n)]
            if len(feet) != 1:
                raise ValueError("Need one opposite foot.")
            return feet[0]

        def mirror():
            dst = other()
            for a in m.ROLL:
                c.setAttr(dst + "." + a, c.getAttr(n + "." + a) * (-1 if "Twist" in a else 1))
            for k, v in m.pivots(n).items():
                for a in m.TR[3:]:
                    c.setAttr(m.pivots(dst)[k] + "." + a, c.getAttr(v + "." + a) * (1 if a == "rx" else -1))

        def key():
            m.key(n, m.ROLL + m.TR)
            for x in m.pivots(n).values():
                m.key(x, m.TR[3:])

        f.addLayout(line(self.btn("Mirror pose", mirror), self.btn("Key pose", key)))
        self.fields(f, n, ["BallRoll", "ToeRoll", "HeelRoll", "HeelTwist", "ToeTwist"])
        f = self.page(tr("신발 · 곡선", "Shoes"))
        shoe = combo(["Custom"] + list(m.SHOES))
        shoe.setCurrentText(m.meta(n, "rtShoePreset", "Custom"))
        b = spin(c.getAttr(n + ".RollBreakAngle"), 0, 85)
        s = spin(c.getAttr(n + ".ToeStraightAngle"), 10, 120)
        curve = combo(m.CURVES)
        if c.objExists(n + ".RollCurve"):
            curve.setCurrentIndex(c.getAttr(n + ".RollCurve"))
        else:
            curve.setEnabled(False)

        def preset(k):
            if k in m.SHOES:
                x, y = m.SHOES[k]
                b.setValue(x)
                s.setValue(y)

        shoe.currentTextChanged.connect(preset)
        f.addWidget(shoe)
        f.addLayout(line("Break", b, "Straight", s))
        f.addLayout(line("Curve", curve))

        def apply():
            if s.value() - b.value() < 1:
                raise ValueError("Straight ≥ Break + 1°")
            m.tag(
                n,
                "rtShoePreset",
                shoe.currentText() if m.SHOES.get(shoe.currentText()) == (b.value(), s.value()) else "Custom",
            )
            c.setAttr(n + ".RollBreakAngle", b.value())
            c.setAttr(n + ".ToeStraightAngle", s.value())
            if curve.isEnabled():
                c.setAttr(n + ".RollCurve", curve.currentIndex())

        f.addWidget(self.btn(tr("적용", "Apply"), apply))

        def ramp():
            from maya import mel

            c.select(m.meta(n, "rtCustomRoll"))
            mel.eval("openAEWindow")

        if curve.isEnabled():
            f.addWidget(self.btn("Edit Custom Ramp", ramp))
        f.addLayout(
            line(
                self.btn(tr("접지점 저장", "Save shoe rest"), lambda: m.shoe_rest(n, True)),
                self.btn(tr("접지점 복원", "Restore shoe rest"), lambda: m.shoe_rest(n)),
            )
        )
        self.guides(self.page(tr("피벗", "Guides")), n, other)

    def Hands(self):
        self.poses(self.owner._current_finger_roll(), True)

    def poses(self, node, hand):
        f = self.page(tr("포즈", "Poses"))
        a, b = combo([]), combo([])

        def refresh(name=""):
            data = e.library(hand, node)[1]
            for box in (a, b):
                box.clear()
                for k in data:
                    icon = e.pose_dir() / (hashlib.sha1(k.encode()).hexdigest() + ".png")
                    if icon.exists() and not hand:
                        box.addItem(G.QIcon(str(icon)), k)
                        box.setIconSize(Q.QSize(64, 64))
                    else:
                        box.addItem(k)
                if name:
                    box.setCurrentText(name)

        refresh()
        f.addLayout(line("A", a, "B", b))
        ratio = spin(0)
        power = spin(1)
        f.addLayout(line("A → B", ratio, "Intensity", power))
        keep = W.QCheckBox(tr("발음 유지", "Preserve vowels"))
        keep.setChecked(True)
        if not hand:
            f.addWidget(keep)

        def apply(target):
            if not a.count():
                raise ValueError("Save a pose first.")
            e.blend(
                target, hand, a.currentText(), b.currentText(), ratio.value(), power.value(), keep.isChecked()
            )
            if hand:
                self.owner._sync_finger_sliders()

        def apply_key():
            apply(node)
            if hand:
                m.key(node, list(e.fingers(node)))
            else:
                out = e.values(node)
                if keep.isChecked():
                    out.pop("JawInput", None)
                    for t, _, r, _ in e.mapping(node):
                        if r in list(e.VOWELS):
                            out.pop(t, None)
                e.write(node, out, True)

        f.addLayout(
            line(
                self.btn(tr("포즈 적용", "Apply pose"), lambda: apply(node)),
                self.btn("Apply + Key", apply_key),
            )
        )
        if hand:

            def mirror():
                other = [n for n in finger_roll.list_finger_rolls() if m.long(n) != m.long(node)]
                if len(other) != 1:
                    raise ValueError("Need one opposite hand.")
                finger_roll.copy_grip(node, other[0])
                self.owner._sync_finger_sliders()

            f.addWidget(self.btn(tr("반대 손에 복사", "Mirror current grip"), mirror))
        name = W.QLineEdit()
        name.setPlaceholderText(tr("새 포즈 이름", "New pose name"))

        def save():
            if name.text() in e.library(hand, node)[1]:
                raise ValueError("Choose a new name.")
            e.save_pose(node, name.text(), hand)
            refresh(name.text())

        f.addLayout(line(name, self.btn(tr("저장", "Save"), save)))
        if not hand:
            f.addWidget(
                W.QLabel(tr("썸네일은 현재 뷰포트를 사용합니다.", "Thumbnail uses the current viewport."))
            )

    def restore(self):
        if self.preview:
            state = self.preview
            self.preview = None
            for p, v in state.items() if isinstance(state, dict) else [state]:
                if c.objExists(p):
                    c.setAttr(p, v)

    def Face(self):
        target = self.owner._fac_ai_target()
        bs = target
        if not ai.plan_host(target):
            raise ValueError(tr("블렌드셰이프가 없습니다.", "No blendShape found."))
        self.setWindowTitle(
            "BONE2CTRL   /   " + (tr("모든 블렌드셰이프", "All blendShapes") if bs.startswith("__ALL__") else bs)
        )
        rows = e.mapping(target)
        f = self.page(tr("매핑", "Map"))
        layout = combo(e.PROFILES)
        layout.setCurrentText(e.profile(target))
        search = W.QLineEdit()
        search.setPlaceholderText(tr("모프 검색", "Find morph"))
        left = combo([tr("화면 왼쪽  R", "Left on screen  R"), tr("화면 왼쪽  L", "Left on screen  L")])
        left.setCurrentIndex(int(m.meta(ai.plan_host(target), "rtBoardScreenLeft", "R") == "L"))
        f.addLayout(line(layout, left, search))
        table = W.QTableWidget(len(rows), 3)
        table.setHorizontalHeaderLabels(
            [tr("원본", "Source"), tr("배치", "Slot"), tr("예상 위치", "Placement")]
        )
        table.verticalHeader().hide()
        table.horizontalHeader().setSectionResizeMode(0, qt_enum(W.QHeaderView, "ResizeMode", "Stretch"))
        table.setColumnWidth(1, 151)
        table.setColumnWidth(2, 98)
        table.setEditTriggers(qt_enum(W.QAbstractItemView, "EditTrigger", "NoEditTriggers"))
        choices = {}
        previous = ai.load_plan(target)

        from . import face_board

        defaults = {t: role for t, _, role, _ in rows}
        hints = {
            t: e.brow_layout.infer(t, jp, e.face.friendly_morph_label(t, jp), reg) for t, jp, _, reg in rows
        }

        def data():
            return {
                k: dict(
                    previous.get(k, {}),
                    role=w.currentText(),
                    manual=bool(previous.get(k, {}).get("manual") or defaults[k] != w.currentText()),
                )
                for k, w in choices.items()
                if k in previous or defaults[k] != w.currentText()
            }

        animated = {
            t for t, (plug, _) in e.drivers(target).items() if plug and c.keyframe(plug, q=True, kc=True)
        }
        names = {
            "Face": tr("얼굴", "Face"),
            "EYE": tr("눈", "Eye"),
            "BOTH EYES": tr("양쪽 눈", "Both eyes"),
            "BROW": tr("눈썹", "Brow"),
            "BROWS": tr("양쪽 눈썹", "Both brows"),
            "CHEEK": tr("볼", "Cheek"),
            "NOSE / CHEEKS": tr("볼 · 코", "Nose / cheeks"),
            "SPEECH": tr("발음", "Speech"),
            "MOUTH": tr("입", "Mouth"),
            "TEETH / TONGUE": tr("치아 · 혀", "Teeth"),
            "WHOLE FACE": tr("얼굴 전체", "Whole face"),
            "EFFECTS": tr("효과", "Effects"),
            "OTHER": tr("미분류", "Other"),
            "Limit": tr("개수 초과", "Over limit"),
            "Classic": tr("자동", "Auto"),
        }
        reasons = {
            "copy": (tr("같은 모양", "Copy"), tr("다른 모프와 움직임이 똑같습니다.", "Moves exactly like another morph.")),
            "body": (tr("몸", "Body"), tr("얼굴이 아니라 몸을 움직입니다.", "Moves the body, not the face.")),
            "still": (tr("움직임 없음", "Moves nothing"), tr("움직이는 점이 없습니다.", "No point moves.")),
            "ai": (tr("AI가 제외", "Left out by AI"), tr("AI 배치에서 뺀 모프입니다.", "The AI layout left it out.")),
            "chosen": (tr("직접 제외", "Left out"), tr("skip을 고른 모프입니다.", "You chose skip.")),
        }
        nodes = ai._bs_list(target)

        def filter_rows(q):
            for i, (t, *_) in enumerate(rows):
                fields = [table.item(i, 0).text(), choices[t].currentText(), table.item(i, 2).text()]
                table.setRowHidden(i, q.lower() not in " ".join(fields).lower())

        def locations():
            profile = layout.currentText()
            left.setEnabled(True)
            roles = {t: w.currentText() for t, w in choices.items()}
            places, seats = {}, {}
            if profile != "Classic":
                seats = e.seats(nodes, data(), animated)
                shown = [t for t, seat in seats.items() if seat.shown]
                limit = self.owner.fac_max_spin.value()
                if limit and len(shown) > limit:
                    keep = set(e.prioritized(shown, {t: seats[t].role for t in shown}, previous, profile, animated, limit))
                    places.update((t, "Limit") for t in shown if t not in keep)
                    shown = [t for t in shown if t in keep]
                around, _ = e.place(shown, seats, animated, profile, "RL"[left.currentIndex()],
                                    (face_board.HEAD_FRAME_W, face_board.HEAD_FRAME_TOP, face_board.HEAD_FRAME_BOT),
                                    face_board.MOUTH_CENTER_Y)
                places.update(dict.fromkeys(shown, "Face"))
                for block in around["blocks"]:
                    places.update((t, block.title) for control in block.items for t in control.names)
            for i, (t, *_) in enumerate(rows):
                location = "Classic" if profile == "Classic" else places.get(t, "-")
                result = names.get(location, location)
                tip = ""
                if location == "-" and seats[t].why:
                    result, tip = "-  " + reasons[seats[t].why][0], reasons[seats[t].why][1]
                    if seats[t].why == "copy":
                        tip += "\n= " + seats[t].reading.same
                if result == location and location[-2:] in (" L", " R"):
                    result = names.get(location[:-2], location[:-2]) + location[-2:]
                if location == "Face" and roles[t].startswith("Brow"):
                    side, zone, _ = e.brow_layout.describe(roles[t])
                    label = {
                        "Inner": tr("머리", "Inner"),
                        "Mid": tr("산", "Arch"),
                        "Outer": tr("꼬리", "Tail"),
                        "Whole": tr("전체", "Whole"),
                    }[zone]
                    result = (tr("양쪽", "Both") if side == "C" else side) + " · " + label
                cell = W.QTableWidgetItem(result)
                cell.setToolTip(tip or result)
                color = (
                    "#73d5bc"
                    if location == "Face"
                    else "#ffc373"
                    if location in ("OTHER", "Limit", "-")
                    else "#a9cbee"
                )
                cell.setForeground(G.QColor(color))
                table.setItem(i, 2, cell)
            filter_rows(search.text())

        for i, (t, jp, role, reg) in enumerate(rows):
            w = combo(list(ai.ROLE_INFO))
            w.setCurrentText(role)
            item = W.QTableWidgetItem(t + ("   " + jp if jp else ""))
            item.setToolTip(t + "   " + jp)
            table.setItem(i, 0, item)
            table.setCellWidget(i, 1, w)
            choices[t] = w
        for w in choices.values():
            w.currentTextChanged.connect(locations)
        layout.currentTextChanged.connect(locations)
        locations()
        search.textChanged.connect(filter_rows)

        def preview(i, col):
            self.restore()
            t = rows[i][0]
            src = next(b for b in ai._bs_list(target) if c.objExists(b + "." + t))
            p, scale = e.face._resolve_writable_driver(src, t)
            if p and c.getAttr(p, settable=True):
                if c.autoKeyframe(q=True, state=True) and c.keyframe(p, q=True, kc=True):
                    raise ValueError("Disable Auto Key for preview.")
                self.preview = p, c.getAttr(p)
                c.setAttr(p, scale)

        table.cellClicked.connect(lambda i, j: self.run(lambda: preview(i, j)))
        f.addWidget(table, 1)
        has_brow_morph = any(r.startswith("Brow") and r != "skip" for _, _, r, _ in rows)
        if not has_brow_morph:
            with character.scope(e.face.character_of(bs)):
                brow_jnts = e.face.inspect_facial_rig()["facial_joints"]["brows"]
            if brow_jnts:
                jb_note = W.QLabel(
                    tr(
                        "눈썹 모프가 없어 눈썹 조인트 {}개를 자동 감지해 보드에 연결합니다.".format(len(brow_jnts)),
                        "No brow morphs found — {} brow joints will be auto-bound on the board.".format(len(brow_jnts)),
                    )
                )
                jb_note.setStyleSheet("color: #73d5bc;")
                jb_note.setWordWrap(True)
                f.addWidget(jb_note)
        f.addWidget(
            W.QLabel(
                tr(
                    "원본을 클릭해 미리보기 · 모프가 움직이는 부위 옆에 배치됩니다.",
                    "Click source to preview. Every control stands beside the part its morph moves.",
                )
            )
        )

        def transfer(export):
            dialog = W.QFileDialog.getSaveFileName if export else W.QFileDialog.getOpenFileName
            path = dialog(self, "BONE2CTRL", str(e.pose_dir()), "JSON (*.json)")[0]
            if not path:
                return
            if export:
                Path(path).write_text(
                    json.dumps(
                        dict(profile=layout.currentText(), screenLeft="RL"[left.currentIndex()],
                             plan={k: dict(data().get(k, {}), role=w.currentText()) for k, w in choices.items()}),
                        ensure_ascii=False,
                        indent=2,
                    ),
                    "utf8",
                )
            else:
                raw = json.loads(Path(path).read_text("utf8"))
                layout.setCurrentText(raw.get("profile", "Custom"))
                left.setCurrentIndex(int(raw.get("screenLeft", "R") == "L"))
                for t, v in raw.get("plan", raw).items():
                    if t in choices and v["role"] in ai.ROLE_INFO:
                        by_name = hints[t] and layout.currentText() == "Classic"
                        corrected = e.brow_layout.resolve(v, hints[t]) if by_name else v["role"]
                        with Q.QSignalBlocker(choices[t]):
                            choices[t].setCurrentText(corrected)
                locations()

        f.addLayout(
            line(
                self.btn("Import", lambda: transfer(False)),
                self.btn("Export", lambda: transfer(True)),
                self.btn(tr("미리보기 종료", "End preview"), self.restore),
            )
        )

        def build():
            self.restore()
            if target != self.owner._fac_ai_target():
                raise ValueError("BlendShape selection changed. Reopen this panel.")
            plan = data()
            # Explicit assignments win over ambiguous automatic duplicates.
            defaults = {row[0]: row[2] for row in rows}
            plan = {k: v for k, v in plan.items() if k in previous or v["role"] != defaults[k]}
            ai.save_plan(target, plan)
            m.tag(ai.plan_host(target), "rtBoardProfile", layout.currentText())
            m.tag(ai.plan_host(target), "rtBoardScreenLeft", "RL"[left.currentIndex()])
            self.owner._build_facial_gui()
            self.close()

        f.addWidget(self.btn(tr("매핑 저장 및 보드 생성", "Save mapping + build"), build))
        f = self.page(tr("표정", "Edit"))
        baseline = e.values(bs)
        roles = {t: r for t, j, r, g in e.mapping(bs)}
        masters_edit = e.face.board_masters(bs)
        if len(masters_edit) == 1:
            try:
                roles.update(json.loads(m.meta(masters_edit[0], "rtRoles", "{}") or "{}"))
            except ValueError:
                pass
        roles.update(BothBlink="Blink", JawInput="JawOpen")
        region = combo(["Selected", "Vowels", "Eye", "Brow", "Mouth", "Changed", "All"])
        f.addWidget(region)

        def edit(key):
            current = e.values(bs)
            selected_targets = set()
            for n in c.ls(sl=True, l=True) or []:
                selected_targets.update(m.meta(n, "rtMorphTarget").split(","))
            result = {}
            for t, v in current.items():
                role = roles.get(t, "Other")
                group = region.currentText()
                if (
                    group == "All"
                    or (group == "Selected" and t in selected_targets)
                    or (group == "Changed" and abs(baseline.get(t, 0) - v) > 1e-5)
                    or (group == "Vowels" and role in list(e.VOWELS))
                    or group == ai.ROLE_INFO.get(role, (None, "Other"))[1]
                ):
                    result[t] = v if key else 0
            count = e.write(bs, result, key)
            if key:
                baseline.update(result)
            return str(count) + " channels"

        f.addLayout(line(self.btn("Reset", lambda: edit(False)), self.btn("Key", lambda: edit(True))))

        def copy(side):
            vals = e.values(bs)
            from . import face_plan

            seats = e.seats(ai._bs_list(bs), ai.load_plan(bs))
            byrole = {r: t for t, r in roles.items() if "Extra" not in r}
            twins = {
                t: byrole[r[:-1] + ("R" if r[-1] == "L" else "L")]
                for r, t in byrole.items()
                if r.endswith(("_L", "_R")) and r[:-1] + ("R" if r[-1] == "L" else "L") in byrole
            }
            twins = dict(face_plan.mirrors(seats), **twins)
            out = {}
            for t, source in twins.items():
                own = seats[t].side if t in seats and seats[t].side in ("L", "R") else roles.get(t, "")[-1:]
                if source in vals and (not side or own != side):
                    out[t] = vals[source]
            e.write(bs, out)

        f.addLayout(
            line(
                self.btn("L → R", lambda: copy("L")),
                self.btn("R → L", lambda: copy("R")),
                self.btn("Swap", lambda: copy("")),
            )
        )
        masters = e.face.board_masters(bs)
        if len(masters) == 1:
            self.fields(
                f,
                masters[0],
                ["FaceSymmetry", "LipNormalize", "JawGain", "JawInput", "BothBlink", "BrowJointRange"],
            )
        self.poses(bs, False)
        f = self.page(tr("시선", "Gaze"))
        eyes = e.face.owned_by(bs, c.ls("*.rtEyeSpan", o=True, l=True) or [])
        if len(eyes) == 1:
            n = eyes[0]
            self.fields(f, n, ["FollowHead", "EyeSpacing", "Convergence", "LidFollow"])
            f.addWidget(
                self.btn(
                    tr("눈꺼풀 연결", "Link eyelids"),
                    lambda: [
                        e.gaze_link(n, b)
                        for b in ai._bs_list(bs)
                        if any(
                            row[2] in ("Blink", "Wink_L", "Wink_R", "EyeWide", "EyeWide_L", "EyeWide_R")
                            for row in e.mapping(b)
                        )
                    ],
                )
            )

            def camera():
                cam = c.lookThru(q=True)
                if c.nodeType(cam) == "camera":
                    cam = m.parent(cam)
                m.switch_space(n, cam)
                c.xform(n, ws=True, t=m.pos(cam))
                m.key(n, m.TR[:3])

            f.addWidget(self.btn(tr("카메라 응시", "Look at camera"), camera))
            f.addWidget(self.btn("Release", lambda: m.switch_space(n, original=True)))
        else:
            f.addWidget(
                self.btn(
                    tr("시선 리그 생성", "Build eye aim"), lambda: (self.owner._build_eye_aim(), self.close())
                )
            )

    def Twist(self):
        f = self.page(tr("비틀기", "Twist"))
        mode = combo(["Keep", "Auto", "Manual", "Merge"])
        axis = combo("XYZ")
        f.addLayout(line(mode, axis))
        note = W.QLabel(
            tr(
                "드라이버를 먼저 선택한 후 보조 본을 순서대로 선택하세요.\nAuto는 순서대로 회전을 나눕니다. Merge는 정리 계획만 표시합니다.",
                "Select driver, then helper joints in order. Auto distributes local twist. Merge opens the cleanup preview.",
            )
        )
        note.setWordWrap(True)
        f.addWidget(note)
        ratios = W.QLineEdit()
        ratios.setPlaceholderText("0.25, 0.5, 0.75")
        f.addWidget(ratios)

        def bones():
            nodes = c.ls(sl=True, l=True, type="joint")
            if len(nodes) < 2:
                raise ValueError("Driver + helpers")
            return nodes

        def weights(joints):
            return (
                [float(x) for x in ratios.text().split(",")]
                if mode.currentText() == "Manual"
                else [(i + 1) / len(joints) for i in range(len(joints) - 1)]
            )

        def preview():
            self.restore()
            nodes = bones()
            values = weights(nodes)
            if len(values) != len(nodes) - 1:
                raise ValueError("Check ratios.")
            plugs = [n + ".rotate" + axis.currentText() for n in nodes[1:]]
            if any(c.connectionInfo(p, isDestination=True) or not c.getAttr(p, settable=True) for p in plugs):
                raise ValueError("Use free helper channels.")
            self.preview = {p: c.getAttr(p) for p in plugs}
            for p, v in zip(plugs, values):
                c.setAttr(p, self.preview[p] + v * 30)

        def apply():
            self.restore()
            method = mode.currentText()
            self.owner.cleanup_twists_chk.setChecked(method == "Merge")
            if method == "Merge":
                self.owner._auto_plan_dbone_cleanup()
            elif method != "Keep":
                nodes = bones()
                m.twist_setup(nodes[0], nodes[1:], axis.currentText(), weights(nodes))
            self.close()

        f.addLayout(line(self.btn("Preview 30°", preview), self.btn("Restore", self.restore)))
        f.addWidget(self.btn(tr("적용", "Apply"), apply))


def board_tooltips(panel, master):
    """Limit hit testing to the dedicated face viewport and idle mouse hovers."""
    from maya.api import OpenMaya as om
    from maya.api import OpenMayaUI as ui

    view = ui.M3dView.getM3dViewFromModelPanel(panel)
    widget = wrapInstance(int(view.widget()), W.QWidget)
    knobs = [
        n
        for n in c.listRelatives(master, ad=True, f=True, type="transform") or []
        if c.objExists(n + ".rtMorphTarget")
    ]
    try:
        jb_map = json.loads(m.meta(master, "rtJointBrowMap", "{}") or "{}")
    except ValueError:
        jb_map = {}

    def _tip(raw_target):
        if not jb_map:
            return raw_target
        parts = [jb_map.get(p, p) for p in raw_target.split(",")]
        uniq = list(dict.fromkeys(parts))
        return ", ".join(uniq)

    labels = {n: _tip(m.meta(n, "rtMorphTarget")) for n in knobs}

    class Hover(Q.QObject):
        def eventFilter(self, obj, event):
            if event.type() != qt_enum(Q.QEvent, "Type", "ToolTip"):
                return False
            radius = widget.devicePixelRatioF()
            pt = event.pos()
            best = 16 * radius
            label = ""
            try:
                for node, name in labels.items():
                    x, y, visible = view.worldToView(om.MPoint(*m.pos(node)))
                    distance = abs(pt.x() * radius - x) + abs((widget.height() - pt.y()) * radius - y)
                    if visible and distance < best:
                        best, label = distance, name
                if label:
                    W.QToolTip.showText(event_global_pos(event), label, widget)
                    return True
            except RuntimeError:
                return False
            return False

    widget.kallosHover = Hover(widget)
    widget.installEventFilter(widget.kallosHover)
