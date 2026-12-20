---
name: ui-ux-accessibility
description: Plans or reviews user interfaces for task clarity, coherent interaction, responsive behavior, accessibility, and usability evidence. Use when designing, building, or reviewing a user-facing screen, flow, form, or component. Not for backend-only changes or purely visual brand work.
---

# UI, UX, and accessibility

## When to use

- Designing or building a new screen, flow, form, or component.
- Changing how an existing user-facing flow behaves.
- Reviewing a UI change for usability or accessibility.

Do not use it for backend-only changes or for brand and visual identity work with no interaction design. For the API behind a screen, use `api-design`.

## Workflow

1. Identify users, their goal, context of use, constraints, and success measure.
2. Inspect the existing design system and similar screens; reuse their components and patterns instead of inventing a parallel visual language.
3. Map the flow and every state: empty, loading, error, success, and recovery paths, before styling.
4. Design for keyboard navigation, visible focus and logical focus order, semantic structure, screen-reader labels, contrast, zoom and reflow, and reduced motion.
5. Check responsive layouts and interaction states using realistic content, including long text and missing data.
6. Validate with automated accessibility checks plus manual keyboard and screen-reader review where available; record limitations.
7. Review usability assumptions with users or evidence when the change materially affects task completion.

## Example

Weak acceptance criterion:

```text
Add a "Delete project" button to the settings page.
```

Reviewable acceptance criteria:

```text
- Button uses the design system's destructive button and sits in the "Danger zone" section.
- Opens a confirmation dialog: focus moves to the dialog, Esc and Cancel close it,
  focus returns to the button.
- Confirm stays disabled until the project name is typed; the reason is shown as text, not only color.
- Loading: button shows progress and ignores repeat clicks. Error: message in the dialog
  with a retry. Success: redirect to the project list with a status message announced to screen readers.
- Works at 320px width and 200% zoom; passes the automated accessibility check with no new violations.
```

## Output

A concise flow or component proposal and acceptance checklist, with these explicit:

- User goal, entry points, and the flow, including all states.
- Components reused from the design system, and any new ones with the reason.
- Keyboard, focus, labels, contrast, motion, and responsive behavior.
- How accessibility and usability were or will be checked, and the known limitations.

## Done when

- Empty, loading, error, and success states are defined for each screen.
- The whole flow can be completed with a keyboard alone, with visible focus.
- No state is signalled by color alone, and text meets the project's contrast requirement.
- The layout works at narrow widths and at 200% zoom.
- Automated checks ran, and the manual checks that were or were not done are stated.

## Boundaries

- Do not claim accessibility conformance from automated scans alone.
- Do not use color as the only signal or remove user control for motion or consent.
- Do not copy a visual design without authorization or an applicable design-system source.
