# Interactive surface equipment viewer

Dashboard entry: select a well on the main dashboard and open **Surface equipment** (نمای تجهیزات).
Direct route: `/well3d?well=DEH-01`. The surface equipment view is the default single-well view; the existing wellbore and field views remain available.

Production and drilling are distinct conceptual visualizations, not a combined as-installed configuration. The production tree has independently selectable wellhead/base, master valves, cross, swab, wing valves, choke, pressure instrumentation, meter and flowline. Drilling includes an illustrative connector, spool, pipe ram, shear ram, annular, hydraulic lines and aggregate stack. The geometry is not dimensionally surveyed or OEM-certified. No commands are issued.

Data rules:
- API payloads are used without substituting individual missing fields; placeholders are displayed for missing values.
- Forced offline mode or unavailable API uses the explicitly labeled local Dehloran simulation. API availability does not establish field validity.
- Aggregate BOP metadata is shown only on the aggregate stack; individual ram status is not inferred.
- Master/wing/choke remain source channel names, not validated equipment tag mappings.

Verification:
1. `cd frontend/web`, `npm ci`, `npm run build:offline`, `node scripts/check-surface-equipment.cjs`.
2. Start the portal on 127.0.0.1:43817; open the dashboard or the direct route.
3. Switch production/BOP; select every listed component and the corresponding 3D mesh; verify the persistent inspector and visible selected marker.
4. Drag horizontally through a complete orbit, zoom, activate/stop auto-rotation, reset the camera, change wells and confirm data refresh.
5. Test with unavailable API and missing data; inspect the simulation label and unavailable fields. Test keyboard navigation, narrow screens and WebGL-disabled fallback.

The 3D representation is read-only and does not demonstrate operational or safety-system certification. Field asset tag mapping, OEM drawings, calibration, and site acceptance remain required.
