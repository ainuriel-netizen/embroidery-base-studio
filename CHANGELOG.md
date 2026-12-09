## 0.5.2
- Направления полукрестов: общая настройка, палитра, прямоугольная область.
- Универсальные четыре прокола для полукрестов; изображение сохраняет один стежок.
- Сохранение настроек в EBS, Undo/Redo, проверка принадлежности области исходной схеме.
- Отдельная фактура бэкстича и французских узелков.
- 39 тестов, 9 прежних конфигураций без изменений геометрии.

# 0.5.1 — Tent / Half cross

- Import OXS tent objects with direction 1 = backslash, 2 = slash.
- Correct two-endpoint geometry, cell footprints, schematic and realistic previews; preserve per-palette adaptations.
- Three new automated tests and private real-pattern verification script.
- All eight prior configurations unchanged; new Key regression passes.

# 0.5.0 — Visualization preview

- Отдельный read-only рендерер и окно визуализации.
- Крестики и бисер в физическом масштабе, изменение цвета основы, размера бисера, толщины нитей, верхней диагонали, разрешения и фона.
- PNG с DPI и прозрачностью по выбору.
- Шесть новых тестов; производственная геометрия не изменена.

# 0.4.2 — Calibration & Production
- Count presets 12 / 12.5 / 14 / 16 / 18 and custom input; independent axes preserved.
- Standard eight-part calibration generator with STL/SVG/DXF/maps/CSV, no OXS required.
- Local weak-web and edge-clearance visualization, report data.
- Mouse placement and removal of round attachments (eyelet/fringe), Undo/Redo.
- Save/load production profiles (process, kerf, common diameter, thickness, density).
- 27/27 automated tests; 8/8 real-pattern regression cases against 0.4.1.
- Windows and physical manufacturing not checked; no new large-STL optimization, no automatic fringe arrays or realistic visualization yet.

# 0.4.1 — French knots
- Parse, preserve and render knot ornaments; reuse existing final holes; flag unmatched positions for manual assessment.
- Conservative metadata encoding repair, original properties retained.
- Four new core test methods and GUI knot marker assertion. 21/21 passed under Linux/Xvfb.
- Eight regression cases across seven OXS designs: exact equality of coordinates, radii, base and drilled geometry, and all existing metrics against 0.4.0.
- Windows and physical manufacturing not retested. No automatic knot-to-bead conversion or new holes.

# 0.3.3 — automated stability checks
- Added 13 core tests and one multi-step GUI test, portable runner, Windows test launcher.
- Fixed non-finite, zero and negative dimension validation before geometry creation.
- Linux run: 14 tests passed; five real-pattern geometry scenarios passed.
- Original Windows launcher unchanged. New test BAT not executed on Windows.
- Full-size STL performance remains unverified.

# 0.3.1 — Windows launcher fix
- Detect Python base prefix and set local Tcl/Tk paths when available.
- Test Tk initialization before launching and distinguish startup errors.
- Geometry and editor behavior unchanged. Windows launcher itself not executed in Linux.

# 0.3.0 — experimental interactive editor
- Interactive cut toggling including small detected candidates; hole add/delete/move and diameter overrides.
- Grid snapping, preview layers, manual Undo/Redo, embedded OXS project format .ebs.
- Individual hole radii in calculation, SVG/DXF and extruded geometry; outside-hole highlighting.
- Guard against silently invalidated cut IDs after contour changes.
- Tests: GUI on Scottish pattern, project roundtrip, small export fixture. Full-size export not verified in this version.
- v0.2 remains a separate archive.

## 0.3.2
Windows launcher: removed nested CMD command substitution; checks known Python 3.13 location first, then reads base_prefix via temporary file. Editor unchanged. Windows execution not tested here.

## 0.4.0
- Векторизованная сборка STL, производственные настройки, крепления, kerf, диагностические ZIP и тестовые пластины. 17 автоматических тестов.

## 0.5.3
- Knot adaptation with explicit approval; auto-fit preview resolution; fabric-mode warning annotation. See RELEASE_0.5.3.md.

## 0.5.4
См. RELEASE_0.5.4.md — адаптация дробного бэкстича и уникальное распределение узелков.

## 0.5.5
- Объединение прямых стежков и оценка наклона при перемещении дробных концов; категории предложений.
