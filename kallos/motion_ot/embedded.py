"""Embed the OT panel without loading or unloading a standalone Maya plug-in."""
from maya import cmds
from ..qt_compat import QtWidgets as W
from .. import ui_undo
from .ui import Panel, Qt
from .words import tr


class MotionPage(W.QScrollArea):
    def __init__(self,host):
        super().__init__(host)
        self.setFrameShape(W.QFrame.NoFrame)
        self.setWidgetResizable(True)
        p=self.panel=Panel(self)
        p.setWindowFlags(Qt.Widget)
        p.setAttribute(Qt.WA_DeleteOnClose,False)
        p.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Expanding)
        self.setWidget(p)
        self._defaults=self.snapshot()
        p.show()

    def snapshot(self):
        p=self.panel
        return (p.preset.currentIndex(),{k:v.value() for k,v in p.controls.items()},
                [getattr(p,k).isChecked() for k in self.fields],
                [a.isChecked() for a in p.axes],p.collider_ids)

    fields=('up','down','ignore','physics','loop','guard','split','collision','layer','auto')

    def _kallos_restore(self,state):
        p=self.panel
        preset,values,checks,axes,ids=state
        p.preset.setCurrentIndex(preset)
        for k,v in values.items():p.controls[k].setValue(v)
        for k,v in zip(self.fields,checks):getattr(p,k).setChecked(v)
        for a,v in zip(p.axes,axes):a.setChecked(v)
        p.set_colliders(ids)
        p.mode_changed()

    def reset_to_defaults(self):
        before=self.snapshot()
        self._kallos_restore(self._defaults)
        ui_undo.record(self,before,self._defaults,live=True)

    def after_scene_undo(self):
        p=self.panel
        if not p.bake_btn.isEnabled():return
        # An undo can restore a preview replaced by a bake. Recover ownership
        # only by its UUID, never by a possibly reused layer name.
        for uid in reversed(list(p.history)):
            layers=cmds.ls(uid,type='animLayer') or []
            if not layers:continue
            name=layers[0]
            p.layer_id=uid
            p.temporary=p.history[uid] if name.startswith('OT_Preview_') else None
            muted=cmds.animLayer(name,q=True,mute=True)
            p.toggle.setEnabled(True)
            p.toggle.setText(tr('결과 보기') if muted else tr('원본 보기'))
            p.sync()
            p.status.setText(name+('  ·  원본 표시 중' if muted else '  ·  결과 표시 중'))
            return
        p.temporary=p.layer_id=None
        p.toggle.setEnabled(False)
        p.sync()
        if p.history:p.status.setText('현재 적용된 레이어가 없습니다.')

    def closeEvent(self,event):
        if self.panel.temporary:
            cmds.warning('OT 미리보기를 Maya 레이어로 유지했습니다.')
        super().closeEvent(event)

