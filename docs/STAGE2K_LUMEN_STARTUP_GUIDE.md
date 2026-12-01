# Stage 2K — LUMEN startup guide

## Daily use

Open PowerShell in the LUMEN project root.

```powershell
Set-Location 'C:\Users\bete2\Desktop\Load_Forecast_FYP_v2.0'
.\start_lumen.ps1
.\status_lumen.ps1
.\stop_lumen.ps1
```

Startup checks the existing PostgreSQL 19 service and verifies a real connection to `Load-Forecast-V2` with the Stage 2F table. It then ensures the JPEG receiver, sync worker, FastAPI backend and Vite are ready in that order. It opens the dashboard after the Vite check passes. Use `-NoBrowser` for terminal-only startup.

If execution policy blocks a script, apply the override to the spawned PowerShell process only.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_lumen.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\status_lumen.ps1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\stop_lumen.ps1
```

## Hardware, data and logs

- Use the flashed independent LCD and push-plus-preview camera firmware. Power both boards and connect the camera and PC to the same trusted LAN. PostgreSQL, the backend and the Vite frontend can be checked with the boards offline.
- The launcher checks that the destination in the private camera upload header is a current IP address on the Windows host. If it differs, restore the matching LAN address or review provisioning separately. The script never changes firmware or the firewall.
- The default preview address is `192.168.1.178`. If the camera moved, confirm its new address and pass `-CameraHost '<verified private IPv4>'` to start and status. To update a managed backend's settings, stop it with the launcher, then start it with the new address.
- Receiver listens on LAN TCP 8002. LUMEN backend and Vite listen on loopback ports 8001 and 5173. The preview proxy reads the key directly from the existing private camera header via the Stage 2I backend launcher.
- Receiver and sync both use `C:\Users\bete2\Desktop\final year project\stage2e\evidence-stage2f`. Starting the receiver can add new physical acquisitions while the camera is powered. The launcher does not run migrations or import the earlier Stage 2E test spool.
- Per-service stdout and stderr logs and process ownership records are under `%LOCALAPPDATA%\LUMEN\stage2k`. Ownership records contain the supervisor PID, creation time and stop marker. They contain no credentials.

## Health and recovery

- An occupied port reports the PID. The launcher verifies managed process ancestry, then probes the receiver's API description, the authenticated LUMEN acquisition API and the LUMEN frontend. It can reuse a matching, reachable external backend or Vite process and a single external sync worker tree pointing to the production spool. An external receiver is refused because its spool cannot be verified from the listener. Stop external services from their original terminals if you want the launcher to manage their lifecycle.
- A sync process entry establishes process presence. A fresh accepted timestamp establishes recent acquisition activity. An authenticated MJPEG response establishes preview reachability. Status checks preview headers and closes the connection without storing frames. Stop dashboard preview before running status if it holds the single preview connection.
- Camera HTTP 401 on an unauthenticated reachability probe is expected. If the dashboard preview is unavailable, check port 8002 and the receiver logs. Failed camera pushes pause preview for 15 seconds. Check camera IP and the configured private header if preview remains unavailable while uploads succeed.
- If database preflight fails, check the PostgreSQL service and backend private environment file. If a service times out or exits, inspect its newest error log. Startup rolls back services started during that attempt. Shutdown signals the managed Windows process groups and uses targeted child-tree termination if graceful shutdown is unavailable. Pending evidence remains available for the next sync.
- To roll back to manual commands, run the managed shutdown, then use the existing Stage 2H launch procedure and Stage 2I preview launcher. Leave PostgreSQL and the production evidence directory in place.

## Verified results

- PowerShell 5.1 parsed the launcher scripts and Python syntax checks passed.
- PostgreSQL 19 connected to the production database and returned the existing Stage 2F table. Vite and authenticated acquisition reads responded successfully. The saved-image probe returned HTTP 200 with `image/jpeg`.
- A controlled conflicting listener on port 8002 was reported with its owning PID. The launcher did not terminate it.
- The first receiver attempt exposed Windows process timestamp precision differences. Ownership now records and compares creation time from the same Windows process provider. After the fix, two starts reused one managed receiver, shutdown completed through Uvicorn's normal shutdown path, and a subsequent start created a new tracked receiver that also stopped gracefully.
- The initial receiver run accepted 14 physical uploads before cleanup. The corrected repeat-start window accepted five more, and the immediate restart/shutdown check accepted zero. These are HTTP 202 receipt counts, not independent OCR accuracy results. Status saw a new accepted PostgreSQL acquisition and HTTP 200 from the authenticated multipart preview. The check did not save preview frames. Normal JPEG uploads used the production Stage 2F evidence directory.
- PostgreSQL and the existing external sync worker, backend and Vite remained running. An all-services cold start and shutdown were not exercised because those three services predated the launcher. The bounded receiver was stopped at the end, so camera preview may pause again until startup runs.

## Node.js startup troubleshooting

When Vite needs to start, the launcher checks for a compatible Node executable on the current PATH, in common Windows installation locations and in the registered Codex runtime. It validates the selected executable and passes its full path to Vite. An already healthy LUMEN frontend can be reused without resolving Node.

To select an existing installation explicitly, set a process-scoped override before starting.

```powershell
$env:NODE_EXE = 'C:\path\to\node.exe'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start_lumen.ps1
Remove-Item Env:NODE_EXE
```

Vite 8.1.5 requires Node 20.19+ in the Node 20 line or Node 22.12+. Windows PowerShell 5.1, using only the persisted user and machine PATH, verified automatic discovery of the installed Node v24.22.3, a valid override, an invalid-override diagnostic and a fresh Vite instance returning HTTP 200 on a temporary port.
