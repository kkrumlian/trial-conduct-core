# Contributing

Thanks for helping improve Trial Conduct Core. Issues and pull requests are welcome: modelling gaps, rule errors,
importer bugs and real-world test cases are the most useful.

## Licence of contributions

Trial Conduct Core is licensed under the [Apache License 2.0](LICENSE). By contributing, you agree that your
contribution is licensed under the same terms.

## Sign your commits (DCO)

Every commit must be signed off under the [Developer Certificate of Origin 1.1](https://developercertificate.org/).
It certifies that you wrote the change, or otherwise have the right to submit it under this project's licence.
Add the sign-off with `git commit -s`, which appends:

```
Signed-off-by: Your Name <you@example.com>
```

Use your real name. Pull requests with unsigned commits can't be merged.

## Before you open a pull request

- Follow [MODELING-GUIDE.md](MODELING-GUIDE.md) for ontology and rule changes.
- Run `python3 validate.py` and the relevant scripts in `validation/`.
- Don't add patient data, customer data or licensed dictionary content (such as MedDRA).
