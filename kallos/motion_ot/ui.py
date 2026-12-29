from functools import partial
import traceback
from maya import cmds, OpenMayaUI
from ..qt_compat import QtCore, QtGui, QtWidgets as W, shiboken
from . import scene
from ..ui_scale import px
from .words import tr
from .solver import Options

Qt = QtCore.Qt
ON, OFF = Qt.Checked, Qt.Unchecked

PRESETS={
    '머리카락 · 물리 8 / 1 / 10':{},
    '머리카락 · 짧은 가닥':dict(smoothness=5,scale=.6,overshoot=6,limit=40),
    '옷자락':dict(smoothness=6,scale=.8,overshoot=7,limit=38,strength=84),
    '날갯짓':dict(smoothness=5,scale=.45,overshoot=6,delay=.5,spread=.6,limit=40),
    '꼬리':dict(smoothness=7.5,scale=1.15,overshoot=9,limit=55),
    '긴 귀':dict(smoothness=6,scale=.8,overshoot=9,limit=38),
    '손가락':dict(smoothness=3,scale=.2,overshoot=4,strength=42,limit=10,gravity=0),
    '팔':dict(smoothness=4,scale=.45,overshoot=5,strength=55,limit=20,gravity=0),
    '척추':dict(smoothness=4,scale=.3,overshoot=4,strength=38,limit=10,gravity=0),
    '애니메틱 · 물리 OFF  3 / 1':dict(physics=False,timing=3),
    '애니메틱 · 포즈 강조':dict(physics=False,timing=1.5,spread=.9,limit=45,protect=35),
}
FIELDS={
    'radius':('반경',.01,100,' cm',2,'모든 충돌 대상에 공통으로 적용하는 반경입니다.'),
    'margin':('여유 거리',0,20,' cm',2,'표면과 체인 사이에 남길 거리입니다.'),
    'strength':('강도',0,150,' %',0,'현재 포즈와 보정 회전을 섞습니다.'),
    'smoothness':('부드러움',2,9,'',2,'Smoothness · 높을수록 목표를 천천히 따라갑니다.'),
    'timing':('마디 시간차',.1,6,' f',2,'물리 OFF의 Smoothness입니다. 각 마디가 부모를 따라가기까지 걸리는 기본 프레임 수입니다.'),
    'scale':('오버랩',.1,6,' ×',2,'값을 높이면 캐릭터가 이동할 때 머리카락이나 꼬리가 더 크게 휘어집니다. 본 크기는 그대로입니다.'),
    'overshoot':('오버슈트',0,10,'',2,'이전 속도를 남겨 방향 전환 후의 반동을 만듭니다.'),
    'delay':('시작 지연',0,15,' f',2,'첫 마디의 추가 지연입니다. 물리 모드의 기본 반응은 이미 지연을 포함합니다.'),
    'spread':('마디 지연',0,8,' f',2,'자식 마디마다 더하는 지연입니다.'),
    'limit':('각도 제한',1,180,' °',0,'마디당 최대 보정 각도입니다.'),
    'inertia':('이동 관성',0,150,' %',0,'위치 변화가 회전에 미치는 영향입니다.'),
    'gravity':('중력',0,250,' %',0,'씬의 위쪽 축 반대로 작용합니다.'),
    'protect':('키 포즈 보호',0,100,' %',0,'키가 있는 프레임에서 로컬 보정을 줄입니다.'),
}

def ancestors(path):
    p=path.rpartition('|')[0]
    while p:
        yield p
        p=p.rpartition('|')[0]


def maya_window():
    ptr = OpenMayaUI.MQtUtil.mainWindow()
    return shiboken.wrapInstance(int(ptr), W.QWidget) if ptr else None


def row(layout,*items):
    line = W.QHBoxLayout()
    line.setSpacing(6)
    layout.addLayout(line)
    for w in items:
        if w is None:
            line.addStretch()
        elif isinstance(w, str):
            line.addWidget(W.QLabel(w))
        else:
            line.addWidget(w)
    return line


def button(text, fn, tip=''):
    w = W.QPushButton(text)
    w.setAutoDefault(False)
    w.clicked.connect(lambda _=False: fn())
    w.setToolTip(tip)
    w.setMinimumHeight(27)
    return w


def check(text, state=False, tip=''):
    w = W.QCheckBox(text)
    w.setChecked(state)
    w.setToolTip(tip)
    return w


def group(parent, title):
    box = W.QGroupBox(title)
    parent.addWidget(box)
    inner=W.QVBoxLayout(box)
    inner.setContentsMargins(7,8,7,7)
    return inner


class Response(W.QWidget):
    """Step response at the active scene rate, independent of scene evaluation."""
    def __init__(self,panel):
        super().__init__()
        self.panel=panel
        self.setMinimumHeight(82)
        self.setToolTip('한 번 움직인 목표점이 멈췄을 때 첫 마디가 따라가는 비율입니다. 실제 리그 궤적은 미리보기에서 확인하세요.')

    def paintEvent(self,event):
        from .dynamics import response
        painter=QtGui.QPainter(self)
        try:
            painter.setRenderHint(QtGui.QPainter.Antialiasing)
            w,h=self.width(),self.height()
            painter.fillRect(0,0,w,h,QtGui.QColor('#22272d'))
            opt=self.panel.options()
            g,m,_,_=response(opt.smoothness,opt.overshoot,self.panel.fps)
            pos=vel=0.
            values=[]
            for i in range(49):
                goal=max(0,min(1,i-opt.delay-2-(0 if opt.physics else opt.timing)))
                if opt.physics:
                    vel=m*vel+g*(goal-pos)
                    pos+=vel
                else:
                    pos=goal*goal*(3-2*goal)
                values.append(pos*opt.strength/100)
            top=max(1.35,max(values)*1.1)
            def pt(i,v):
                return QtCore.QPointF(px(10)+i*(w-px(20))/48,h-px(12)-v*(h-px(32))/top)
            painter.setPen(QtGui.QColor('#4b565f'))
            for i in range(0,49,12):painter.drawLine(pt(i,0),pt(i,top))
            for v in [0,1]:painter.drawLine(pt(0,v),pt(48,v))
            painter.setPen(QtGui.QColor('#c8d4da'))
            painter.drawText(px(9),px(15),tr('첫 마디 반응    ·    48 f'))
            painter.drawText(w-px(112),px(15),tr('최대  %.0f %%')%(max(values)*100))
            painter.setPen(QtGui.QPen(QtGui.QColor('#62d6ba'),2.0))
            painter.drawPolyline(QtGui.QPolygonF([pt(i,v) for i,v in enumerate(values)]))
        finally:
            painter.end()


class Panel(W.QDialog):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName('OTXMotionPanel')
        self.setWindowTitle(tr('오버랩'))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint,False)
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.controls={}
        self.seeds=[]
        self.node_ids={}
        self.layer_id=None
        self.history={}
        self.temporary=None
        self.fps=scene.om.MTime(1,scene.om.MTime.kSeconds).asUnits(scene.om.MTime.uiUnit())
        self.setStyleSheet('QDialog#OTXMotionPanel QPushButton {padding-left:4px;padding-right:4px;} QDialog#OTXMotionPanel QGroupBox {padding-left:2px;padding-right:2px;} QDialog#OTXMotionPanel QGroupBox {font-weight: bold; margin-top: 9px; padding-top: 8px;} QGroupBox::title {subcontrol-origin: margin; left: 9px;}')
        main=W.QVBoxLayout(self)
        main.setContentsMargins(4,6,4,6)
        main.setSpacing(6)
        self.preset=W.QComboBox()
        self.preset.addItems([tr(name) for name in PRESETS])
        self.preset.setMinimumWidth(100)
        self.preset.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        self.physics=check(tr('물리'),True,'끄면 시간차를 따라가는 애니메틱 모드가 됩니다.')
        self.loop=check(tr('루프'),False,'마지막 프레임을 시작 포즈로 닫습니다. 재생할 때 중복 끝 프레임은 빼세요.')
        line=row(main,tr('프리셋'),self.preset,button(tr('초기화'),self.apply_preset),None,self.physics,self.loop)
        line.setStretch(1,2)
        split=W.QHBoxLayout()
        split.setSpacing(8)
        main.addLayout(split,1)
        left=W.QVBoxLayout()
        right=W.QVBoxLayout()
        split.addLayout(left,39)
        split.addLayout(right,61)
        target=group(left,tr('체인'))
        self.up=check(tr('부모 포함'))
        self.down=check(tr('자식 포함'),True)
        self.ignore=check(tr('첫 본 제외'),True,'체인의 맨 위를 고정합니다. hair_main을 선택했다면 켜세요.')
        row(target,button(tr('선택 담기'),self.load_selection),button(tr('추가'),self.append_nodes),button(tr('비우기'),self.clear_nodes))
        row(target,self.up,self.down,self.ignore)
        self.filter=W.QLineEdit()
        self.filter.setPlaceholderText(tr('이름으로 필터링'))
        self.filter.setClearButtonEnabled(True)
        target.addWidget(self.filter)
        self.tree=W.QTreeWidget()
        self.tree.setHeaderLabels([tr('본 / 컨트롤러'),tr('처리')])
        self.tree.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
        self.tree.header().setStretchLastSection(False)
        self.tree.header().setSectionResizeMode(0,W.QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1,W.QHeaderView.ResizeToContents)
        self.tree.setMinimumSize(212,158)
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(False)
        self.tree.itemDoubleClicked.connect(lambda it,_:cmds.select(it.data(0,Qt.UserRole),r=True))
        target.addWidget(self.tree,1)
        self.summary=W.QLabel()
        row(target,button(tr('체크'),partial(self.mark,ON),'선택 행 또는 필터 결과 전체'),button(tr('해제'),partial(self.mark,OFF),'선택 행 또는 필터 결과 전체'),None,self.summary)
        row(target,button(tr('체크한 대상 선택'),self.select_checked),button(tr('선택 행 반전'),self.invert))
        self.filter.textChanged.connect(self.search)
        for w in (self.up,self.down):w.toggled.connect(self.rebuild)
        self.ignore.toggled.connect(self.count_targets)
        self.tree.itemChanged.connect(self.count_targets)
        out=group(left,tr('프레임 범위'))
        self.first,self.last=W.QSpinBox(),W.QSpinBox()
        for s in (self.first,self.last):s.setRange(-1000000,1000000)
        for w in (self.first,self.last): w.setFixedWidth(64)
        self.get_range()
        row(out,self.first,'–',self.last,button(tr('재생 범위'),self.get_range),button(tr('선택 구간'),self.selected_range,'시간 슬라이더에서 Shift 드래그한 구간을 가져옵니다.'))
        self.graph=Response(self)
        right.addWidget(self.graph)
        movement=group(right,tr('움직임'))
        for fld in ('strength','smoothness','timing','scale','overshoot','delay','spread','limit'):
            self.slider(movement,fld,*FIELDS[fld])
        self.axes=[check(a,True) for a in 'XYZ']
        row(movement,tr('회전 축'),None,*self.axes)
        self.tabs=W.QTabWidget()
        right.addWidget(self.tabs)
        for tabname in [tr('세부 조절'),tr('충돌 방지')]:
            tab=W.QWidget()
            self.tabs.addTab(tab,tabname)
            lay=W.QVBoxLayout(tab)
            if tabname==tr('세부 조절'):
                for fld in ['inertia','gravity','protect']:self.slider(lay,fld,*FIELDS[fld])
                self.guard=check(tr('뒤집힘 방지'),True,'목표가 피벗을 지나칠 때 급격한 반전을 제한합니다.')
                self.split=check(tr('가지별 방향'),False,'각 마디에서 실제 자식 방향을 사용합니다. 갈라지는 체인에 유용합니다.')
                row(lay,self.guard,None,self.split)
            else:
                self.collision=check(tr('충돌 방지 사용'),False)
                self.contact_count=W.QLabel()
                row(lay,self.collision,None,self.contact_count)
                row(lay,button(tr('선택 등록'),self.register_colliders,tr('한 개는 구, 직접 연결된 부모와 자식은 캡슐입니다.')),button(tr('비우기'),lambda:self.set_colliders(())))
                self.set_colliders(())
                for fld in ('radius','margin'):
                    self.slider(lay,fld,*FIELDS[fld])
                    for w in self.controls[fld].widgets:
                        self.collision.toggled.connect(w.setEnabled)
                        w.setEnabled(False)
        right.addStretch()
        self.layer=check(tr('새 레이어에 베이크'),True)
        self.auto=check(tr('완료 후 재생'))
        self.toggle=button(tr('원본 보기'),self.compare)
        self.toggle.setEnabled(False)
        self.keep=button(tr('미리보기 유지'),self.retain,'현재 결과를 독립된 레이어로 남깁니다.')
        self.remove=button(tr('미리보기 제거'),self.remove_preview)
        self.preview_btn=button(tr('미리보기'),partial(self.bake,True),'다시 누르면 같은 임시 레이어를 새 계산으로 교체합니다.')
        self.bake_btn=button(tr('베이크'),partial(self.bake,False))
        self.bake_btn.setObjectName('Primary')
        for w in (self.preview_btn,self.bake_btn):
            w.setMinimumHeight(36)
            w.setMinimumWidth(110)
        row(main,self.layer,self.auto,None,self.keep,self.remove)
        line=row(main,button(tr('재생 / 정지'),self.play),self.toggle,self.preview_btn,self.bake_btn)
        line.setStretch(2,1)
        line.setStretch(3,1)
        self.status=W.QLabel(tr('본이나 컨트롤러를 선택하고 선택 담기를 누르세요.'))
        self.status.setWordWrap(True)
        main.addWidget(self.status)
        self.count_targets()
        self.sync()
        self.preset.currentIndexChanged.connect(self.apply_preset)
        self.physics.toggled.connect(self.mode_changed)
        for spin in self.controls.values():spin.valueChanged.connect(lambda *_:self.graph.update())
        self.apply_preset()
        self.resize(810,690)

    def sync(self):
        if self.temporary:
            self.history[self.temporary[0]]=self.temporary
        if self.layer_id:
            self.history.setdefault(self.layer_id,None)
        while len(self.history)>128:self.history.pop(next(iter(self.history)))
        for w in (self.keep,self.remove):w.setEnabled(bool(self.temporary))
        self.preview_btn.setText(tr('미리보기 갱신') if self.temporary else tr('미리보기'))

    def mode_changed(self,*_):
        physics=self.physics.isChecked()
        for name,visible in [('smoothness',physics),('timing',not physics)]:
            for w in self.controls[name].widgets:w.setVisible(visible)
        for name in ('overshoot','gravity'):
            for w in self.controls[name].widgets:w.setEnabled(physics)
        self.controls['spread'].widgets[0].setText(tr('마디 지연') if physics else tr('자식 추가 지연'))
        self.controls['delay'].widgets[0].setText(tr('시작 지연') if physics else tr('첫 마디 추가'))
        for idx,(key,vals) in enumerate(PRESETS.items()):
            text=tr(key)
            if idx==self.preset.currentIndex() and physics!=vals.get('physics',True):
                text=text.split(' · ')[0]+' · '+tr('물리')+(' ON' if physics else ' OFF')
            if self.preset.itemText(idx)!=text:self.preset.setItemText(idx,text)
        self.graph.update()

    def apply_preset(self,*_):
        settings=list(PRESETS.values())[self.preset.currentIndex()]
        for key,ctrl in self.controls.items():
            if key in ("radius","margin"):continue
            ctrl.setValue(settings.get(key,getattr(Options(),key)))
        self.physics.setChecked(settings.get('physics',True))
        self.mode_changed()

    def append_nodes(self):
        self.seeds=list(dict.fromkeys(self.seeds+scene.selection()))
        self.rebuild()

    def clear_nodes(self):
        self.node_ids.clear()
        self.seeds=[]
        self.rebuild()

    def search(self,*_):
        query=self.filter.text().strip().casefold()
        for it,name in self.items():it.setHidden(query not in name.split('|')[-1].casefold())

    def invert(self):
        self.tree.blockSignals(True)
        for it in self.tree.selectedItems():
            if not it.isHidden():it.setCheckState(0,OFF if it.checkState(0)==ON else ON)
        self.tree.blockSignals(False)
        self.count_targets()

    def set_colliders(self,ids):
        self.collider_ids=tuple(ids)
        self.contact_count.setText(tr('대상 %d개')%len(ids))
        self.contact_count.setToolTip('\n'.join(cmds.ls(list(ids),long=True) or []) if ids else '')

    def register_colliders(self):
        nodes=[n for n in cmds.ls(sl=True,long=True,objectsOnly=True) or [] if cmds.objectType(n,isAType='transform')]
        if not nodes:
            cmds.warning(tr('본이나 컨트롤러를 선택하세요.'))
            return
        self.set_colliders(tuple(dict.fromkeys(cmds.ls(nodes,uuid=True))))

    def options(self):
        return Options(**{n:w.value() for n,w in self.controls.items()},
            physics=self.physics.isChecked(),collision=self.collision.isChecked(),
            colliders=self.collider_ids,layer=self.layer.isChecked(),
            axes=tuple(w.isChecked() for w in self.axes),loop=self.loop.isChecked(),
            guard=self.guard.isChecked(),split=self.split.isChecked(),skip_root=self.ignore.isChecked())

    def retain(self):
        if not self.temporary:return
        layers=cmds.ls(self.temporary[0],type='animLayer')
        if layers:
            if layers[0].startswith('OT_Preview_'):
                cmds.rename(layers[0],'OT_Result_01')
            self.status.setText('레이어를 유지합니다. 다음 계산에 포함하지 않으려면 원본 보기를 누르세요.')
        self.temporary=None
        self.sync()

    def remove_preview(self):
        if not self.temporary:return
        try:
            with scene.transaction():scene.discard(self.temporary)
        except Exception as err:
            self.status.setText(str(err))
            return
        self.temporary=None
        self.layer_id=None
        self.toggle.setEnabled(False)
        self.sync()
        self.status.setText('미리보기를 제거했습니다.')

    def reject(self):
        if self.isWindow():
            super().reject()

    def closeEvent(self,event):
        # Never remove keys on close. An unattended preview stays as a native layer.
        if self.temporary:
            cmds.warning('미리보기를 Maya 레이어로 남겼습니다. 다시 계산할 때는 해당 레이어를 음소거하세요.')
        super().closeEvent(event)


    def slider(self,layout,name,label,lo,hi,unit,precision,tip):
        caption=tr(label)
        if name=="scale":
            caption=caption.capitalize()
            tip=tr(tip)
        text=W.QLabel(caption)
        text.setMinimumWidth(67)
        spin=W.QDoubleSpinBox()
        spin.setDecimals(precision)
        spin.setRange(lo,hi)
        spin.setSuffix(unit)
        spin.setSingleStep(.1 if precision else 1)
        spin.setFixedWidth(80)
        spin.setKeyboardTracking(False)
        slide=W.QSlider(Qt.Horizontal)
        scale=10**precision
        slide.setRange(round(lo*scale),round(hi*scale))
        slide.valueChanged.connect(lambda v:spin.setValue(v/scale))
        spin.valueChanged.connect(lambda v:slide.setValue(round(v*scale)))
        for w in (text,spin,slide):
            w.setToolTip(tr(tip))
        row(layout,text,slide,spin)
        spin.widgets=(text,slide,spin)
        self.controls[name]=spin
        spin.setValue(getattr(Options(),name))

    def get_range(self):
        self.first.setValue(round(cmds.playbackOptions(q=True,min=True)))
        self.last.setValue(round(cmds.playbackOptions(q=True,max=True)))

    def selected_range(self):
        from maya import mel
        from math import ceil
        slider=mel.eval('$otxTimeSlider = $gPlayBackSlider')
        if not slider or not cmds.timeControl(slider,q=True,rangeVisible=True):
            self.status.setText('Maya 시간 슬라이더에서 Shift를 누른 채 여러 프레임을 드래그하세요.')
            return
        a,b=cmds.timeControl(slider,q=True,rangeArray=True)
        self.first.setValue(ceil(a))
        self.last.setValue(ceil(b)-1)

    def load_selection(self):
        self.node_ids.clear()
        self.seeds=scene.selection()
        self.filter.clear()
        self.tree.clear()
        self.rebuild()
        self.status.setText(tr('체크한 항목의 현재 키와 부모 움직임을 읽습니다.') if self.seeds else '선택한 대상이 없습니다.')
        if self.seeds:
            from .bridge import existing
            if existing(self.checked(),active_only=True):
                self.status.setText(tr('선택한 대상에 활성 애니메이션 레이어가 있습니다. 중복 적용에 주의하세요.'))
        if self.seeds and not self.target_count:
            self.status.setText('기준만 선택됐습니다. 첫 본 제외를 끄거나 부모를 포함하세요.')

    def items(self):
        for i in range(self.tree.topLevelItemCount()):
            it=self.tree.topLevelItem(i)
            yield it,it.data(0,Qt.UserRole)

    def rebuild(self,*_):
        prev={n:it.checkState(0) for it,n in self.items()}
        self.tree.blockSignals(True)
        self.tree.clear()
        names=scene.selection(self.up.isChecked(),self.down.isChecked(),self.seeds)
        name_set=set(names)
        for n in names:
            level=sum(1 for p in ancestors(n) if p in name_set)
            it=W.QTreeWidgetItem(self.tree,['    '*level+n.split('|')[-1],''])
            it.setToolTip(0,n)
            it.setData(0,Qt.UserRole,n)
            self.node_ids.setdefault(n,cmds.ls(n,uuid=True)[0])
            it.setCheckState(0,prev.get(n,ON))
        self.tree.blockSignals(False)
        self.search()
        self.count_targets()

    def checked(self):
        return [n for it,n in self.items() if it.checkState(0)==ON]

    def count_targets(self,*_):
        names=set(self.checked())
        self.tree.blockSignals(True)
        count=0
        for it,n in self.items():
            if n not in names:
                text=tr('제외')
            elif self.ignore.isChecked() and not any(p in names for p in ancestors(n)):
                text=tr('기준')
            else:
                text=tr('적용')
                count+=1
            it.setText(1,text)
        self.tree.blockSignals(False)
        if count and getattr(self,'target_count',0)==0 and self.status.text().startswith('기준만'):
            self.status.setText(tr('체크한 항목의 현재 키와 부모 움직임을 읽습니다.'))
        self.target_count=count
        self.summary.setText(tr('적용 %d / %d')%(count,self.tree.topLevelItemCount()))

    def mark(self,state):
        self.tree.blockSignals(True)
        selected=self.tree.selectedItems()
        for it,_ in self.items():
            if not it.isHidden() and (not selected or it in selected):it.setCheckState(0,state)
        self.tree.blockSignals(False)
        self.count_targets()

    def select_checked(self):
        names=[n for n in self.checked() if cmds.objExists(n)]
        if names:
            cmds.select(names,r=True)

    def play(self):
        cmds.play(state=not cmds.play(q=True,state=True))

    def compare(self):
        layers=cmds.ls(self.layer_id,type='animLayer') if self.layer_id else []
        if not layers:
            self.toggle.setEnabled(False)
            self.status.setText('마지막 베이크 레이어를 찾을 수 없습니다.')
            return
        layer=layers[0]
        mute=not cmds.animLayer(layer,q=True,mute=True)
        cmds.animLayer(layer,e=True,mute=mute)
        self.toggle.setText(tr('결과 보기') if mute else tr('원본 보기'))
        self.status.setText(layer+('  ·  원본 표시 중' if mute else '  ·  결과 표시 중'))

    def bake(self,preview=False):
        if any(cmds.ls(n,uuid=True)!=[self.node_ids.get(n)] for n in self.checked()):
            self.status.setText('씬 또는 대상이 변경됐습니다. 선택 담기로 다시 확인하세요.')
            return
        opt=self.options()
        if preview:opt.layer=True
        if not opt.layer and W.QMessageBox.question(self,tr('직접 베이크'),
            tr('지정 구간에서 변화하는 채널의 원본 키와 탄젠트를 직접 수정합니다. 계속할까요?'),
            W.QMessageBox.Yes | W.QMessageBox.No,W.QMessageBox.No)!=W.QMessageBox.Yes:
            return
        bar=W.QProgressDialog(tr('준비 중'),tr('취소'),0,1000,self)
        bar.setWindowTitle(tr('오버랩'))
        bar.setWindowModality(Qt.ApplicationModal)
        bar.setAutoClose(False)
        bar.setAutoReset(False)
        bar.setMinimumDuration(250)
        def progress(f,label):
            bar.setLabelText(label)
            bar.setValue(int(f*1000))
            if bar.wasCanceled():
                raise InterruptedError('베이크를 취소했습니다.')
        self.bake_btn.setEnabled(False)
        self.preview_btn.setEnabled(False)
        try:
            layer,keys,count,skip=scene.bake(self.checked(),self.first.value(),self.last.value(),opt,progress,self.temporary,preview)
            self.temporary=scene.fingerprint(layer) if preview else None
            self.layer_id=cmds.ls(layer,uuid=True)[0] if layer else None
            self.sync()
            self.toggle.setEnabled(bool(layer))
            self.toggle.setText(tr('원본 보기'))
            msg=tr('%s  ·  %d개 대상  ·  %s키')%(layer or tr('직접 베이크'),count,format(keys,','))
            if skip:
                msg+='  ·  제외 %d건 (툴팁)'%len(skip)
            self.status.setToolTip('\n'.join(skip))
            self.status.setText(msg)
            if self.auto.isChecked():
                cmds.play(state=True)
        except (ValueError,InterruptedError) as err:
            self.status.setText(str(err))
        except Exception as err:
            traceback.print_exc()
            self.status.setText('실행 오류  '+str(err))
        finally:
            self.bake_btn.setEnabled(True)
            self.preview_btn.setEnabled(True)
            bar.close()
            bar.deleteLater()

