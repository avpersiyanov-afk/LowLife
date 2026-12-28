# Access control using Security circuits

The first five buttons on the **ACS** panel follow the workflow from left to right and share one set of mappings. **ACS circuits** on this panel connects one access point. The button with the same name on the separate **ACS circuits** panel creates one circuit per device. Keep the existing Circuits and cables workflow separate, since it renumbers devices by circuit.

## Setup

Shift+click **ACS circuits** and open **Parameters and JSON import**. Export a backup before importing a profile. Import replaces matching ACS settings including the entire mapping table. Names are portable across models that use the same content.

If a legacy mapping for this project exists, import it from settings. This replaces matching symbols and keeps conductors for unchanged roles.

Use **Add mapping** to choose a role, family and optional type. Type rules override family rules. Select an existing row to pick a point-based detail symbol or conductors by key name. Edits are saved immediately. Remove and recreate a mapping to change its role.

- Assign controller and device roles. Set the circuit package parameter and the circuit key schedule name if several are available.
- Set instance address, type designation and Generic Model list parameters. Enter the controller address manually.
- Assign detail symbols, a tag type, junction box, lock relay and power supply. Choose a room-based model supply or a symbol-only supply. Set room and symbol address parameters, optional text type and line styles.

## Workflow

1. **ACS circuits** creates one access point per run. Enter its note, package and exit button power option. Select one controller and the devices. Check port details before confirming. Detectors share one circuit. Long-range readers and intercoms get two consecutive circuits. Exit buttons get an optional second circuit. Standard readers get one. Unmapped devices with two Security ports get two circuits without conductors.
2. A single lock pairs with every selected release. For multiple locks, choose the matching releases. Their first ports join the locks, second ports share a circuit. Without a lock, only the second port is used. Occupied ports, ambiguous conductor keys and connection failures stop the whole batch.
3. **ACS device marking** previews changes for selected or all controllers. Choose **By family** for separate counters per family in circuit and device ID order, counting repeated ports once and naming loads after the first device. Choose **By access point** for the following note-based workflow. Panel names combine type designation and address. Identical notes share an access point number in circuit order. For example, two points on K1 become K1.1 and K1.2. Load names include all devices. When all notes are blank, numbering is separate per designation. Controllers with partial notes or conflicting point assignments are skipped.
4. **Circuit notes** adds or removes a complete note line by package on selected Generic Models. Adding twice keeps a single entry. Avoid fields overwritten by automated route calculations.
5. **ACS schematic** creates new groups on a drafting view. Select a controller and insertion point. Each room frame holds separate note blocks spaced 80 mm apart on paper. Each block gets a box. The first matching room block gets the controller. Other blocks reference it by name. Check room headings, tags and wire alignment for your families. Run the same controller again on this view to update linked groups.
6. **ACS diagnostics** checks connected circuits or the whole model including disconnected equipment. It reports mappings, conductor keys, duplicate controller addresses, missing rooms, circuit issues and linked view status. Marking is compared with the closest of the two supported modes per controller. Click the ID to select the element. This report is read-only.

## Refreshing a schematic

Creating circuits or marking controllers also updates their linked drafting views. For manual model edits run **ACS schematic** on the target view. There is no background watcher. New frames use Russian for the cable group caption in both interface languages. Existing frames with English captions retain them on refresh. Circuit notes, panel names and rooms keep their original model values. Legacy groups and view copies are not adopted. Use clear space for the first placement.

Changed frames are rebuilt with their tags, obsolete frames removed and new ones appended. Unchanged groups stay in place. Pin a group to protect it. The command also skips owned groups and detected changes to geometry, text or tag positions. Move groups together with their tags. When a controller has no remaining devices its last schematic is kept for review. Source edits and view changes have separate transactions. For missing styles or a new blank room, review settings and run the schematic manually.

Settings are stored in `LowLifeSKUD_settings.json`. Project content and parameter bindings must be available separately.
