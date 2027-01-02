# Release setup
Launch scripts/setup_gui.py with a current patched, compatible 64-bit Python (minimum 3.11.5). Choose existing application, data and model folders. The application source and isolated environment are copied into a new versioned release under ICT-SMC-Brain. Existing active release is retained until regression validation succeeds. Cancellation is cooperative between copy steps and during child processes; Windows taskkill terminates the child tree. Progress is milestone-based, not byte-based. Hardware detection reports CPU architecture, logical cores, Windows RAM and GPU names; CPU compute is the default, GPU acceleration is not certified. Minimum free space 10 GiB for application, 1 GiB for each data/model location; actual requirements vary. Preferences are stored in LOCALAPPDATA (home fallback). Data/model paths are passed as environment variables to the launched broker manager; individual consumers still need verification. Legacy install_environment.py remains available for legacy environments and uninstall. New release uninstall and manual rollback UI are not implemented; old releases remain on disk. A crash may leave an install lock requiring inspection. No live trading authorization.

Default installs do not install Pillow. The legacy media extra no longer requires it; bounded image header metadata is implemented in the core, while pixel decoding/OCR remain unavailable and Pillow itself remains quarantined pending a fixed audited upstream release for CVE-2026-137940. Before marking a release validated, the installer runs pip check and pip-audit after all dependency installation; a failed audit prevents activation. The separate Windows media/security job audits and tests the actual replacement profile without ignoring any advisory.

### Local launch diagnostics

Before starting the desktop host, test both fixed IPv4 loopback ports with the
installed environment: `python -m ict_smc_quant.desktop_ports`. The command
returns nonzero if either port cannot be bound and, on Windows when available,
reports local listener PIDs and process names. It does not start or stop any
application. The desktop host repeats the check, binds its own backend before
constructing state, and requires its own frontend startup marker before opening
WebView2. If another process owns a port, identify it and close only a known
conflicting application manually, then retry. No automatic process termination
or alternative port binding is permitted. A successful preflight is not a
reservation, an authentication mechanism, or broker/MT5 readiness evidence.
