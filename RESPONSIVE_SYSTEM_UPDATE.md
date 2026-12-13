# CTG Ministry Hub 2027 — Responsive System Update

## Scope

This update is applied at the shared Streamlit UI layer used by the main `app.py` application. It therefore covers the routes/modules rendered by the hub, including:

- Parish Operations & Reports, including Weekly Report & Monitoring, outreach, visitor/inactive attendance, and devotional reporting
- Census & Member Directory and registration/data tools
- Baptismal and Marriage certificate portals when embedded in the hub
- Parish CRM, Inbox, announcements, and ministry messaging
- Community & System tools, including calendar, AI assistant, settings, security, and data management

## Implemented changes

### `ui_components.py`

- Added a dedicated request-header device classifier for phone, tablet, and desktop defaults. It recognizes common user-agent values and the `Sec-CH-UA-Mobile` client hint while preserving manual device-preview selection.
- Added a shared responsive CSS hardening layer to `inject_enterprise_theme_css()`. All hub routes inherit it without changing module business logic or data access.
- Improved narrow-screen handling for forms, text inputs, buttons, tabs, dialogs/popovers, images/media, long text, and multi-column layouts.
- Kept wide DataFrame/Data Editor/table content inside its own horizontally scrollable area so the whole page does not become wider than the phone screen and editable columns remain reachable.
- Added reduced-motion support for users whose operating system requests less animation.

### `tests/test_ui_navigation_redesign.py`

- Added browser-header device-detection regression tests.
- Added assertions for the shared responsive data-grid and mobile-layout rules.

## Preserved

No application database, workbook, parish data, Google Drive configuration, credentials, authentication logic, role permissions, or report/certificate workflows were intentionally changed. Existing module and backend code remains in place.

## Verification

- Python syntax compilation: passed for the main app and its related modules.
- Automated unit/regression suite: **71 tests passed** when excluding one long-running existing workbook-template regression test.
- The excluded test, `test_v37_rev32_150_50_20_blank_rows_and_kids_fellowship_only_rules`, did not complete within a 5-minute run and remains unverified.
- Actual visual checks in physical phone/tablet browsers have not been performed in this environment; please verify the deployed app on representative screen sizes before production rollout.
