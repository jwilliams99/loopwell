# Loopwell console design

The operator approved a light, high-contrast interface with deep blue
accents, accessible keyboard controls and compact phone layouts. The
console is a working surface for operators checking a host at a desk or
in a bright workspace. Give the current task priority.

## Visual system

Use a system sans stack for offline rendering, tabular numerals for data
and monospace for codes. Use deep navy ink on white or pale blue surfaces,
cobalt actions and a visible blue focus outline. Use teal for healthy
recording, ochre for delayed information and deep red for faults. Pair
each state with words. Maintain at least 4.5 to 1 body text contrast.

Set the Loopwell wordmark beside an original linked-loop mark. On wide
screens, pair a blue illustration of continuous paths with one focused
form. Put the step indicator above the active fields. At phone widths
collapse to a single column, preserving the name, task, action and errors.
Keep form labels visible. Use native controls, 44 px minimum actions,
a short measure, plain explanations and explicit recovery actions.

## Interaction

Keep focus visible, announce errors and move focus to the new task on
step changes. Prevent repeat submission. Make motion optional and never
require hover. Respect reduced motion. Keep credentials and recovery
material out of persistent browser storage.

## References

The [operator journey](docs/ai-planning/complete/loopwell_operator_console.md#operator-journey)
sets the sequence. The [Osprey console](artexpit/console.py) identifies
the fictional routes and application navigation to keep out of this
service. The Loopwell visual decisions come from the approved brief.
React renders the forms and Vite produces local assets. Use native
controls and authored SVGs without a component library.

## Generated business applications

Keep the existing [Operations pages](artexpit/content.py) and their
record links. Carry the same company name, application navigation and
order references across the two additional signed-in applications.

- Dispatch uses deep teal, white and pale mist with a system sans face.
  Group a page of shipments by status. Lead with origin and destination,
  then customer and reference. Put actions on the selected shipment.
- Billing uses warm paper, dark ink, a restrained wine accent, serif
  headings and ruled rows with right-aligned tabular amounts. Pair the
  invoice with the settlement reference and date.
- Use native links and forms. Keep visible focus, explicit status text
  and high contrast. Stack columns and label values on narrow screens.
  No motion, remote assets or JavaScript are needed. Keep the operator
  console branding separate.
