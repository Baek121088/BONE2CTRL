"""MMD Studio panel embedded in BONE2CTRL (Maya 2022-2027 / PySide2 & PySide6).

No private stylesheet: Maya's own Qt theme drives the look, exactly like the other
toolbox tabs (the toolbox STYLE supplies `Subtle` labels and the blue `Primary` button).
All Maya commands execute on the UI thread; only file inspection runs on a QThread.
"""
import json
from pathlib import Path
import traceback

from ..qt_compat import QtCore as C, QtGui as G, QtWidgets as W, amp, qt_enum
from maya import cmds

from ..i18n import T
from ..ui_style import BUTTON_HEIGHT, NoWheelComboBox, NoWheelDoubleSpinBox
from ..ui_undo import UndoChunk
from . import formats, maya_textures, service, texture_recovery

_OK_STATES = ('exact', 'recovered', 'embedded')


def ue_notes(result):
    """What the user should know about a UE character: `result` of an import or the info of an inspection."""
    notes = []
    if result.get('bare'):
        names = result['bare']
        notes.append(T('⚠ No picture for part of the character ({}). Add the folder with these files to Search folders and import again.').format(
            ', '.join(names[:3])+(' …' if len(names) > 3 else '')))
    if result.get('borrowed'):
        folders = sorted({str(Path(p).parent.parent if Path(p).parent.name.lower() == 'textures' else Path(p).parent)
                          for p in result['borrowed']})
        notes.append(T('{} textures were not next to the model and were taken from {}').format(len(result['borrowed']), ', '.join(folders)))
    for name, shown in result.get('hidden', []):
        notes.append(T('{} is hidden: it replaces {} when the hat is off. Select it and press Shift+H to show it.').format(name, shown)
                     if 'hair' in name.lower() else T('{} is hidden: it is another version of {}.').format(name, shown))
    for name in result.get('shadow', []):
        if name not in result.get('lost', []):
            notes.append(T('{} is hidden: it is only the shape of a shadow. The game never draws it.').format(name))
    for name in result.get('lost', []):
        notes.append(T('⚠ A part of this character is not in the files, probably a hat. {} is only the shape of its shadow, so it is hidden. '
                       'Export that part from the game too and import it together with these files.').format(name))
    for name in result.get('alone', []):
        notes.append(T('⚠ {} is only the shape of a shadow, not a part of the character. Import it together with the body.').format(name))
    return notes


class Inspector(C.QThread):
    result = C.Signal(object)
    error = C.Signal(str)

    def __init__(self, path, roots, encoding, parent):
        super().__init__(parent)
        self.path, self.roots, self.encoding = path, roots, encoding

    def run(self):
        try:
            self.result.emit(service.inspect_any(self.path, self.roots, self.encoding))
        except Exception:
            self.error.emit(traceback.format_exc())


def _note(text):
    label = W.QLabel(text)
    label.setObjectName('Subtle')
    label.setWordWrap(True)
    return label


def _button(text, slot, primary=False):
    button = W.QPushButton(amp(text))
    button.setMinimumHeight(BUTTON_HEIGHT)
    if primary:
        button.setObjectName('Primary')
    button.clicked.connect(lambda _=False: slot())
    return button


def _form():
    form = W.QFormLayout()
    form.setLabelAlignment(
        qt_enum(C.Qt, 'AlignmentFlag', 'AlignRight')
        | qt_enum(C.Qt, 'AlignmentFlag', 'AlignVCenter')
    )
    form.setFieldGrowthPolicy(qt_enum(W.QFormLayout, 'FieldGrowthPolicy', 'AllNonFixedFieldsGrow'))
    form.setHorizontalSpacing(8)
    form.setVerticalSpacing(5)
    return form


class MMDStudioPanel(W.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)
        self.settings = C.QSettings('BONE2CTRL', 'ImportStudio')
        self.worker = None
        self.rows = []
        self.busy = False
        self._legacy = None

        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)
        layout.addWidget(_note('PMX / PMD / X · UEModel · VRM 0.x / 1.0 / glTF · FBX / OBJ / USD / ABC / DAE / DXF / MA / MB — ' + T('geometry, rig and texture check')))
        self.tabs = W.QTabWidget()
        layout.addWidget(self.tabs, 1)

        # --- Import ---------------------------------------------------------------
        self.import_tab = W.QWidget()
        import_area = W.QScrollArea()
        import_area.setWidgetResizable(True)
        import_area.setFrameShape(qt_enum(W.QFrame, 'Shape', 'NoFrame'))
        import_area.setWidget(self.import_tab)
        self.tabs.addTab(import_area, T('Import'))
        page = W.QVBoxLayout(self.import_tab)
        page.setContentsMargins(6, 6, 6, 6)
        page.setSpacing(8)

        source = W.QGroupBox(T('Model file'))
        source_layout = W.QVBoxLayout(source)
        source_layout.setSpacing(6)
        row = W.QHBoxLayout()
        row.setSpacing(6)
        self.path = W.QLineEdit(str(self.settings.value('model', '')))
        self.path.setAcceptDrops(False)
        self.path.setPlaceholderText(T('Drop a PMX / PMD / VRM / UEModel / FBX / OBJ / USD / ABC … file on this tab'))
        self.path.textChanged.connect(self.format_changed)
        self.browse = _button(T('Browse'), self.choose_model)
        row.addWidget(self.path, 1)
        row.addWidget(self.browse)
        source_layout.addLayout(row)
        self.inspect_button = _button(T('Inspect model'), self.inspect)
        source_layout.addWidget(self.inspect_button)
        self.info = W.QLabel(T('Inspect a model to see its vertices, materials, bones and morphs (MMD) or its format and texture references (other formats).'))
        self.info.setWordWrap(True)
        source_layout.addWidget(self.info)
        page.addWidget(source)

        options = W.QGroupBox(T('Import settings'))
        form = _form()
        options.setLayout(form)
        self.scale = NoWheelDoubleSpinBox()
        self.scale.setRange(0.000001, 1000000)
        self.scale.setDecimals(6)
        self.scale.setValue(float(self.settings.value('scale', 1)))
        form.addRow(T('Scale'), self.scale)
        self.material = NoWheelComboBox()
        self.material.addItems([T('Default material'), 'Blinn', 'Phong', 'Lambert', 'Standard Surface'])
        self.material.setCurrentIndex(1)
        form.addRow(T('Shader (MMD)'), self.material)
        self.encoding = NoWheelComboBox()
        self.encoding.addItems(['cp932', 'cp949', 'gbk', 'utf-8'])
        self.encoding.setToolTip(T('Legacy text encoding for PMD. PMX uses the UTF encoding in its file header.'))
        form.addRow(T('PMD encoding'), self.encoding)
        self.joints = W.QCheckBox(T('Joints and skin weights'))
        self.joints.setChecked(True)
        self.morphs = W.QCheckBox(T('Vertex morphs → blendShape'))
        self.morphs.setChecked(True)
        self.split = W.QCheckBox(T('Split mesh by material (legacy: no rig or morphs)'))
        self.split.toggled.connect(self.split_changed)
        for w in (self.joints, self.morphs, self.split):
            form.addRow(w)
        self.mmd_only = (self.material, self.encoding, self.joints, self.morphs, self.split)
        self.format_note = _note('')
        form.addRow(self.format_note)
        page.addWidget(options)

        # --- VRM engine options (shown for .vrm / .vrma / .glb / .gltf) ---------------
        self.vrm_box = W.QGroupBox(T('VRM import (VRM 0.x / 1.0 / glTF)'))
        vf = _form()
        self.vrm_box.setLayout(vf)
        self.vrm_look = NoWheelComboBox()
        self.vrm_look.addItem(T('Toon (MToon look)'), 'toon')
        self.vrm_look.addItem(T('Standard Surface'), 'standard')
        self.vrm_look.setToolTip(T('Toon: the shadow side gets the MToon shade color instead of going black.'))
        vf.addRow(T('Material look'), self.vrm_look)
        self.vrm_scale = NoWheelDoubleSpinBox()
        self.vrm_scale.setRange(0.001, 1000.0)
        self.vrm_scale.setDecimals(3)
        self.vrm_scale.setValue(float(self.settings.value('vrm_scale', 1.0)))
        self.vrm_scale.setToolTip(T('1.0 = real size (VRM meters become Maya centimeters). The MMD Scale above is not used for VRM.'))
        vf.addRow(T('VRM scale'), self.vrm_scale)
        self.vrm_weld = NoWheelComboBox()
        self.vrm_weld.addItem(T('Shared (exact, recommended)'), 'shared')
        self.vrm_weld.addItem(T('Full (one connected mesh, easier to edit)'), 'full')
        self.vrm_weld.addItem(T('None (glTF topology as is)'), 'none')
        vf.addRow(T('Mesh welding'), self.vrm_weld)
        self.vrm_rename = W.QCheckBox(T('Rename humanoid bones to BONE2CTRL standard names'))
        self.vrm_rename.setChecked(True)
        self.vrm_rename.setToolTip(T('Hips, Spine, UpperArm_L, Thigh_L … so Arms & Legs, Spine and Picker find them at once. '
                                     'The original name is kept in the Original name attribute.'))
        self.vrm_expr = W.QCheckBox(T('Expression controller drives blendShapes'))
        self.vrm_expr.setChecked(True)
        self.vrm_expr.setToolTip(T('VRM_Expressions node (Happy, Aa, Blink …). Turn off to drive morphs only from the Face page.'))
        self.vrm_anim = W.QCheckBox(T('Import animation (VRMA / glTF)'))
        self.vrm_anim.setChecked(True)
        for w in (self.vrm_rename, self.vrm_expr, self.vrm_anim):
            vf.addRow(w)
        vf.addRow(_note(T('VRM is in meters: it is imported in centimeters (x100) times Scale. '
                          'Textures packed in the file are extracted next to it (or to the cache folder).')))
        page.addWidget(self.vrm_box)

        textures = W.QGroupBox(T('Texture recovery'))
        tf = _form()
        textures.setLayout(tf)
        self.roots = W.QLineEdit()
        self.roots.setPlaceholderText(T('Extra search folders · separate several with ;'))
        tf.addRow(T('Search folders'), self.roots)
        self.cache = W.QLineEdit(str(self.settings.value('cache', '')))
        self.cache.setPlaceholderText(T('Empty = automatic folder that stays / English letters only'))
        tf.addRow(T('Cache folder'), self.cache)
        self.ascii = W.QCheckBox(T('Use copies with English names for textures with other letters in their path'))
        self.ascii.setChecked(True)
        tf.addRow(self.ascii)
        page.addWidget(textures)

        self.import_button = _button(T('Import into Maya'), self.import_model, primary=True)
        page.addWidget(self.import_button)
        page.addStretch(1)

        # --- Texture check -------------------------------------------------------------
        diagnostics = W.QWidget()
        self.tabs.addTab(diagnostics, T('Texture check'))
        dl = W.QVBoxLayout(diagnostics)
        dl.setContentsMargins(6, 6, 6, 6)
        dl.setSpacing(6)
        dl.addWidget(_note(T('When several files match, none is picked automatically. Scene check and repair only touch '
                           'nodes imported with MMD Studio (any format).')))
        self.table = W.QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([T('Status'), T('Original texture'), T('Link / diagnosis')])
        self.table.setSelectionBehavior(qt_enum(W.QAbstractItemView, 'SelectionBehavior', 'SelectRows'))
        self.table.setEditTriggers(qt_enum(W.QAbstractItemView, 'EditTrigger', 'NoEditTriggers'))
        self.table.horizontalHeader().setSectionResizeMode(qt_enum(W.QHeaderView, 'ResizeMode', 'Stretch'))
        self.table.setWordWrap(False)
        dl.addWidget(self.table, 1)
        actions = W.QHBoxLayout()
        actions.setSpacing(6)
        for label, fn in ((T('Check scene'), self.audit), (T('Auto repair'), self.repair), (T('Assign file…'), self.manual)):
            actions.addWidget(_button(label, fn))
        dl.addLayout(actions)
        dl.addWidget(_button(T('Save report (JSON)'), self.save_report))

        # --- Export / Tools ---------------------------------------------------------
        export = W.QWidget()
        self.tabs.addTab(export, T('Export / Tools'))
        el = W.QVBoxLayout(export)
        el.setContentsMargins(6, 6, 6, 6)
        el.setSpacing(6)
        el.addWidget(_note(T('The classic PMX exporter and Human IK tools. Export adds a template root bone.')))
        self.export_all = W.QCheckBox(T('Export every mesh in the scene'))
        self.export_copy = W.QCheckBox(T('Copy textures too (safe with same-name files)'))
        self.export_copy.setChecked(True)
        self.export_joints = W.QCheckBox(T('Include joints'))
        self.export_joints.setChecked(True)
        self.export_morphs = W.QCheckBox(T('Include blendShapes'))
        self.export_morphs.setChecked(True)
        self.export_materials = W.QCheckBox(T('Include materials'))
        self.export_materials.setChecked(True)
        for w in (self.export_all, self.export_copy, self.export_joints, self.export_morphs, self.export_materials):
            el.addWidget(w)
        el.addWidget(_button(T('Export PMX…'), self.export_model))
        el.addWidget(_button(T('Open Human IK tools'), self.human_ik))
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText(T('Progress log and error details'))
        el.addWidget(self.log, 1)

        self.progress = W.QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        layout.addWidget(self.progress)
        self.status = _note(T('Ready · your original model and textures are never changed.'))
        layout.addWidget(self.status)
        self.format_changed(self.path.text())

    # ------------------------------------------------------------------------------
    def roots_list(self):
        return [p.strip() for p in self.roots.text().split(';') if p.strip()]

    def format_changed(self, text):
        vrm = bool(text.strip()) and formats.is_vrm(text.strip())
        self.vrm_box.setVisible(vrm)
        mmd = not text.strip() or formats.is_mmd(text.strip())
        for w in self.mmd_only:
            w.setEnabled(mmd)
        self.scale.setEnabled(not vrm)
        if formats.extension(text.strip()) == '.uemodel':
            self.joints.setEnabled(True)
            self.morphs.setEnabled(True)
            self.format_note.setText(T('UEModel · Select parts together to share joints. Scale 1 = cm. Textures and Materials are detected automatically.') + ' ' + T('Save first. UEModel import cannot be undone.'))
        elif vrm:
            self.format_note.setText(T('VRM / glTF file: imported with the built-in VRM engine (mesh, skin, '
                                       'blendShapes, expressions, MToon materials, humanoid labels).'))
        elif mmd:
            self.split_changed(self.split.isChecked())
            self.format_note.setText('')
        else:
            ext = formats.extension(text.strip()).upper().lstrip('.') or '?'
            self.format_note.setText(T('{} file: imported with Maya\'s own translator. Shaders, joints and morphs stay as in '
                                     'the file; only scale and texture recovery are applied.').format(ext))

    def split_changed(self, value):
        self.joints.setEnabled(not value)
        self.morphs.setEnabled(not value)

    def set_busy(self, value):
        self.busy = value
        self.tabs.setEnabled(not value)
        self.progress.setRange(0, 0 if value else 100)

    def update_progress(self, value, message):
        self.progress.setRange(0, 100)
        self.progress.setValue(value)
        self.status.setText(message)
        W.QApplication.processEvents(qt_enum(C.QEventLoop, 'ProcessEventsFlag', 'ExcludeUserInputEvents'))

    def failure(self, message):
        self.log.appendPlainText(message)
        self.status.setText(T('Failed · see the error details on the Export / Tools tab.'))
        self.progress.setRange(0, 100)
        self.progress.setValue(0)

    def choose_model(self):
        paths, _ = W.QFileDialog.getOpenFileNames(self, T('Choose a model'), self.path.text().split('|')[0], formats.FILE_FILTER)
        self.choose_paths(paths)

    def choose_paths(self, paths):
        if paths:
            if len(paths)>1 and not all(formats.extension(p)=='.uemodel' for p in paths):
                self.status.setText(T('Multiple selection requires UEModel files.'))
                return
            self.path.setText('|'.join(paths))
            self.inspect()

    def inspect(self):
        if self.busy:
            return
        self.set_busy(True)
        self.status.setText(T('Inspecting model and textures…'))
        self.worker = Inspector(self.path.text(), self.roots_list(), self.encoding.currentText(), self)
        self.worker.result.connect(self.inspected)
        self.worker.error.connect(self.failure)
        self.worker.finished.connect(self.inspection_finished)
        self.worker.start()

    def inspection_finished(self):
        self.set_busy(False)
        self.worker.deleteLater()
        self.worker = None

    def inspected(self, value):
        info, diagnostics = value
        if info.get('kind') == 'vrm':
            text = T('{name}\nFormat {format}  ·  Vertices {vertices:,}  ·  Faces {faces:,}\n'
                     'Materials {materials}  ·  Textures {textures}  ·  Joints {bones}  ·  Humanoid bones {humanoid}\n'
                     'Morphs {morphs}  ·  Expressions {expressions}  ·  Spring bones {springs}').format(**info)
            if info.get('author'):
                text += '\n' + T('Author: {}').format(info['author'])
            for note in info.get('warnings', []):
                text += '\n⚠ ' + note
            self.info.setText(text)
        elif info.get('kind') == 'generic':
            text = T('{name}\nFormat {format}  ·  {size_mb:,.1f} MB\n{textures} texture references (confirm with Check scene after import)').format(**info)
            for note in info.get('notes', []):
                text += '\n' + note
            self.info.setText(text)
        else:
            self.info.setText(T('{name}\nVertices {vertices:,}  ·  Faces {faces:,}  ·  Materials {materials}\nBones {bones}  ·  Morphs {morphs}').format(**info))
        if info.get('kind') == 'uemodel':
            self.info.setText('\n'.join([self.info.text(),'UEModel · '+T('Textures')+' '+str(info['textures'])+' · ⚠ '+str(len(info['warnings']))]
                                        +ue_notes(info)))
        self.fill_rows([dict(original=d.original, status=d.status, path=d.path, reason=d.reason, candidates=d.candidates)
                        for d in diagnostics])
        self.status.setText(T('Inspection done · check the paths on the Texture check tab.'))
        self.progress.setValue(100)

    def fill_rows(self, rows):
        self.rows = rows
        self.table.setRowCount(len(rows))
        warn = G.QColor('#e3c472')
        for i, row in enumerate(rows):
            state = row['status']
            issues = row.get('issues', [])
            values = [state + (' / ' + ', '.join(issues) if issues else ''), row['original'],
                      row.get('path') or row.get('reason', '')]
            for j, value in enumerate(values):
                item = W.QTableWidgetItem(value)
                item.setToolTip(json.dumps(row, ensure_ascii=False, indent=2))
                if state not in _OK_STATES or issues:
                    item.setForeground(warn)
                self.table.setItem(i, j, item)

    def import_options(self):
        return dict(
            scale=self.scale.value(), vrm_scale=self.vrm_scale.value(), split=self.split.isChecked(),
            joints=self.joints.isChecked(), morphs=self.morphs.isChecked(), material=self.material.currentIndex(),
            roots=self.roots_list(), cache_dir=self.cache.text() or None, ascii_cache=self.ascii.isChecked(),
            encoding=self.encoding.currentText(),
            vrm_options=dict(material_style=self.vrm_look.currentData(), weld=self.vrm_weld.currentData(),
                             rename_bones=self.vrm_rename.isChecked(), drive_expressions=self.vrm_expr.isChecked(),
                             import_animation=self.vrm_anim.isChecked()))

    def import_model(self):
        if self.busy:
            return
        self.set_busy(True)
        self.status.setText(T('Reading model…'))
        try:
            use = self.import_options()
            encoding, vrm_scale = use.pop('encoding'), use.pop('vrm_scale')
            if formats.is_vrm(self.path.text()):
                use['scale'] = vrm_scale
            result = service.import_any(self.path.text(), legacy_encoding=encoding, progress=self.update_progress, **use)
            self.audit()
            self.settings.setValue('model', self.path.text())
            self.settings.setValue('scale', self.scale.value())
            self.settings.setValue('vrm_scale', self.vrm_scale.value())
            self.settings.setValue('cache', self.cache.text())
            msg = T('Import done · check unresolved items on the Texture check tab.')
            if isinstance(result, dict) and result.get('udim_nodes'):
                msg += T(' ({} UDIM textures were left as they are)').format(len(result['udim_nodes']))
            if isinstance(result, dict) and 'renamed_bones' in result:
                msg = T('VRM import done in {:.1f} s · {} bones renamed to standard names · {} warnings').format(
                    float(result.get('total_seconds', 0.0)), result.get('renamed_bones', 0), len(result.get('warnings', [])))
                for w in result.get('warnings', []):
                    self.log.appendPlainText('VRM: ' + w)
            if isinstance(result,dict) and 'meshes' in result and formats.extension(self.path.text())=='.uemodel':
                msg=T('UEModel · {} meshes · {} joints · {} textures · {} warnings').format(len(result['meshes']),result['bones'],result['textures'],len(result['warnings']))
                for warning in result['warnings']:
                    self.log.appendPlainText('UEModel: '+warning)
                for note in ue_notes(result):
                    self.log.appendPlainText('UEModel: '+note)
                    msg += '\n'+note
            self.status.setText(msg)
        except Exception:
            self.failure(traceback.format_exc())
        finally:
            self.set_busy(False)

    def audit(self, repair=False):
        try:
            with UndoChunk('BONE2CTRL texture check'):  # repairing many textures is one Ctrl+Z
                rows = maya_textures.audit(repair=bool(repair), roots=self.roots_list(),
                                           cache_dir=self.cache.text() or None, ascii_cache=self.ascii.isChecked())
            self.fill_rows(rows)
            self.status.setText(T('{} scene textures · {} problems').format(
                len(rows), sum(bool(r['issues']) or r['status'] not in ('exact', 'recovered') for r in rows)))
        except Exception:
            self.failure(traceback.format_exc())

    def repair(self):
        """What the imported model says first, then the search that also knows renamed and moved files."""
        self.audit(True)
        search = getattr(self.window(), '_recover_textures', None)
        if search and texture_recovery.missing():
            search(self.roots_list())
            self.audit()

    def manual(self):
        index = self.table.currentRow()
        if index < 0 or 'node' not in self.rows[index]:
            self.status.setText(T('Run Check scene first, then select a file node row.'))
            return
        row = self.rows[index]
        path, _ = W.QFileDialog.getOpenFileName(
            self, T('Choose the file for this texture'), '',
            'Textures (*.png *.jpg *.jpeg *.bmp *.tga *.tif *.tiff *.dds *.exr *.iff *.hdr *.tx)')
        if not path:
            return
        try:
            with UndoChunk('BONE2CTRL assign texture'):
                model = json.loads(cmds.getAttr(row['node'] + '.mmdModernModel'))
                original = json.loads(cmds.getAttr(row['node'] + '.mmdModernOriginal'))
                maya_textures.metadata(row['node'], 'mmdModernOverride', json.dumps(path, ensure_ascii=True))
                maya_textures.prepare_file(row['node'], original, model, cache_dir=self.cache.text() or None,
                                           ascii_cache=self.ascii.isChecked())
                self.audit(True)
        except Exception:
            self.failure(traceback.format_exc())

    def save_report(self):
        path, _ = W.QFileDialog.getSaveFileName(self, T('Save texture report'), '', 'JSON (*.json)')
        if path:
            try:
                Path(path).write_text(json.dumps(self.rows, ensure_ascii=False, indent=2), encoding='utf8')
            except Exception:
                self.failure(traceback.format_exc())

    def export_model(self):
        path, _ = W.QFileDialog.getSaveFileName(self, T('Export PMX'), '', 'PMX (*.pmx)')
        if not path:
            return
        if not path.lower().endswith('.pmx'):
            path += '.pmx'
        self.set_busy(True)
        try:
            from .maya_bridge import export_maya_to_pmx
            self.update_progress(10, T('Exporting PMX…'))
            export_maya_to_pmx(
                path,
                scale=1.0,
                include_joints=self.export_joints.isChecked(),
                include_morphs=self.export_morphs.isChecked(),
                include_materials=self.export_materials.isChecked(),
                copy_textures=self.export_copy.isChecked(),
                export_all=self.export_all.isChecked(),
            )
            self.update_progress(100, T('PMX export done'))
        except Exception:
            self.failure(traceback.format_exc())
        finally:
            self.set_busy(False)

    def human_ik(self):
        try:
            from .hik_tool import HumanIKDialog
            if self._legacy is None:
                self._legacy = ui_scale.dialog(HumanIKDialog(self))
            self._legacy.show()
            self._legacy.raise_()
            self._legacy.activateWindow()
        except Exception:
            self.failure(traceback.format_exc())

    def dragEnterEvent(self, event):
        if not self.busy and event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        if not self.busy:
            urls = event.mimeData().urls()
            if urls:
                self.choose_paths([u.toLocalFile() for u in urls if u.isLocalFile()])

    def is_busy(self):
        return self.busy
