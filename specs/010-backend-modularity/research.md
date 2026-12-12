# Research — Backend modularity

- **Feature packages.** FastAPI already supplies router composition and dependency wiring. Use ordinary modules for reusable workflows and explicit arguments for clients. A shared application-wide repository abstraction would add a second interface around the existing Firestore stores. [FastAPI router composition](https://fastapi.tiangolo.com/tutorial/bigger-applications/)
- **Market data.** Share the existing bounded transport and exact JSON parser across provider modules. Move test patches to the transport owner and keep provider and refresh behavior covered by synthetic inputs. Calendar logic remains separate from network adapters.
- **Rebuild.** Preserve streamed input and date buckets. Keep version staging and activation separate, and keep the revision and claim checks in the activation transaction.
- **Dependency enforcement.** Use pytest and Python's standard import tooling for the focused boundary regressions. Import Linter remains an option if rules grow across more packages. [Import Linter](https://import-linter.readthedocs.io/en/stable/contract_types/)
