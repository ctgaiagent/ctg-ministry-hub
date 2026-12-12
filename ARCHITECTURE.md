# CTG Ministry Hub — Scalability & Module Expansion Guide

## How to Build Up New Features Cleanly (Without Bloating `app.py`)

1. **Create a Dedicated Module File or Package**
   - Put new features in their own file (e.g., `finance_reports.py`) or package (e.g., `modules/<feature>/`) with a single Streamlit entry point `render_<feature>_portal()`.
   - Reuse `core/safe_storage.py` (`atomic_write_json`, `cached_read_json`) for crash-safe persistence and `baptismal/database.py` (`DatabaseManager`, WAL-enabled SQLite / PostgreSQL) for relational tables.

2. **Register Navigation & RBAC in One Place**
   - Add the route in `ui_components.py` (`PAGE_ID_TO_APP_MODE` and `get_role_navigation_groups()`).
   - Enforce server-side role and parish checks inside your module's service class — never rely on UI hiding alone.

3. **Keep UI Responsive & Consistent**
   - Use 2-column form grids (`st.columns(2)`) inside `st.form(...)` with `use_container_width=True`.
   - Wrap preview tables and heavy downloads inside `st.expander(...)` or lazy checkboxes so page switches stay instant.

4. **Add Unit Tests Before Pushing**
   - Add a `tests/test_<feature>.py` file and run `python3 -m unittest discover -s tests -v`.
   - Deploy cleanly via `./push_now.sh "Add <feature>"`.
