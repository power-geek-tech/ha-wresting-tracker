# Development, credits and license

[Back to Wrestling Tracker](../README.md)

## Development

```bash
python3.14 -m venv .venv && .venv/bin/pip install -r requirements_test.txt ruff
.venv/bin/pytest tests -q          # never touches the network (recorded real answers)
node --test tests/card/card.test.mjs   # the dashboard card's logic
ruff check custom_components tests && ruff format --check custom_components tests
```

CI runs the tests, the [HACS action](https://github.com/hacs/action) and
[hassfest](https://github.com/home-assistant/actions).

To preview the dashboard card with sample data, run `python -m http.server 8000` from the repository
root and open `http://localhost:8000/wrestling-dashboard-demo.html`.

## Credits and license

- Licensed under the [Apache License 2.0](../LICENSE). See [NOTICE](../NOTICE).
- Adapted in part from [gladys-wrestling-events](https://github.com/William-De71/gladys-wrestling-events)
  by William Deren (Apache-2.0), the same idea for Gladys Assistant. The promotion list, the
  unknown-time and show-kind rules, the duration estimates and the polite day-by-day reading
  strategy come from there, ported to Python.
- Data: [TheSportsDB](https://www.thesportsdb.com), community-maintained. Consider
  [supporting it](https://www.thesportsdb.com/pricing).
- Icon: an original championship-belt design made for this project (source:
  [icon.svg](assets/icon.svg)). It is not any promotion's title belt.
- WWE, AEW, TNA, NJPW, ROH and all show names are trademarks of their owners.
