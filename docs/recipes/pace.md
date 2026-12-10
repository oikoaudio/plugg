# iLok and PACE

Plug-ins licensed through iLok need PACE License Support, a Windows service plus iLok License Manager. Plugg runs PACE in one shared Windows environment, the iLok environment, and installs every iLok-licensed vendor into it. iLok sees that environment as one computer.

This works on the maintainer's system with UA Connect and UADx LA-2A, eight Soundtoys products and soothe v1, activated through iLok License Manager and opened in Bitwig. It is still experimental. Audio after a reboot, project recall across updates, and vendors beyond these have not been checked.

Plugg installs PACE with the vendor's own unmodified MSI. It never edits PACE, its licence checks or a vendor's binaries.

## Setting it up

You need the PACE 6.0.1 MSI (SHA-256 `1db14119…`). UA Connect downloads it, and so do other vendors' installers.

```sh
plugg ilok plan PACE.msi          # checks only
plugg ilok create PACE.msi        # builds the iLok environment
```

A new library uses `plugg-2`. iLok sign-in and activation work on it, tested with one plug-in, and nobody has played an activated plug-in on it yet. To use `plugg-1`, which has the longer record, or if your library was made before 0.3.0 and has no runtime selected, run this first:

```sh
plugg runtime assemble plugg-1    # downloads the patched Wine modules, checks their hashes
plugg runtime select plugg-1      # new environments use it
```

`ilok create` makes a new prefix on the selected runtime, `plugg-1` or `plugg-2`, and gives it a machine identity derived from this computer. It runs the MSI with `msiexec /qn` and records iLok License Manager as the environment's manager. It refuses an untested PACE version, a library that has selected neither runtime, and an existing iLok environment that still records activations or has programs running. An old environment stays on disk, and `licensing-environments.json` lists it under `previous`.

Then add vendors to it:

```sh
plugg recipe setup-existing plugg.universal-audio@1 --installer UA_Connect_1_10_0_3844_Win.exe \
  --environment ~/.local/share/plugg/environments/ILOK_ENVIRONMENT_ID
plugg recipe setup-existing plugg.softube@2 --installer "Softube Central Setup 3.0.5.exe" \
  --environment ~/.local/share/plugg/environments/ILOK_ENVIRONMENT_ID
plugg ilok install SpaceBlender5_5.5.5.19885_64.exe EchoBoyJr5_5.5.5.19885_64.exe --vendor Soundtoys
```

`plugg ilok status` shows the environment's ID. The [UA](universal-audio.md) and [Softube](softube.md) pages cover those two in detail.

`ilok install` runs the installers one after another, each in its own window, and reports whether PACE's files changed.

## Activating

Activation prompts don't pile up. After an install, Plugg loads only the plug-ins that install added or changed, and each new product may ask for activation once. It doesn't reload plug-ins from earlier installs that are still waiting, and closing UA Connect or Softube Central doesn't reload them either.

Some products, Soundtoys among them, ask from inside the plug-in through PACE's activation window. While that window is open, Plugg waits for up to 30 minutes, so you can sign in, activate, start a trial or quit. If the load ends with the window still open, Plugg closes it.

When you're ready, run `plugg ilok open` or press **Open iLok** on the card. Activate in iLok License Manager and close it. Plugg then loads every waiting plug-in and publishes the ones that now work. UA Connect and Softube Central have their own cards under the vendor's name, marked as living in the shared iLok environment. `ilok open ua-connect` and `ilok open softube` open them from the command line.

## Removing a product

Open the iLok environment's cogwheel and choose **Uninstall plug-ins…**. Select the installed package and confirm removal. This includes plug-ins you have hidden from the DAW and trials you never activated. Plugg uses the registered uninstaller in that environment, so it usually needs no original installer. MSI packages are removed through Plugg's confirmation and progress window; other packages use the vendor's registered quiet command when available, or open the vendor's uninstaller. A package may contain several plug-ins. Shared PACE and Microsoft support components are excluded from this chooser.

Close your DAW and vendor windows before removal. Uninstalling does not deactivate a licence; release its activation in iLok first if needed. Cancellation can leave a partial removal, so Plugg checks the installation record before reporting success. The progress window links to the environment folder containing `uninstall.log` and, for MSI packages, `uninstall-msi.log`. The CLI lists the same products with `plugg uninstall --environment <id>` and removes one with `plugg uninstall --environment <id> --product <product-id>`.

## Keeping the activations

iLok ties an activation to what it sees as the machine. Anything that changes the environment's identity, such as a new runtime, a new prefix or a restored copy, can make it look like another computer. Before any of that, deactivate in iLok License Manager. See [licensing safety](../licensing-safety.md). Record what the environment holds with `plugg licensing protect`, and Plugg refuses identity-changing operations until you record a deactivation.

## If the environment is already gone

Deleting or rebuilding an environment without deactivating first does not lose the activations for good. iLok still lists the old environment as a computer, and you can ask for its activations back:

1. Sign in to iLok License Manager on another computer.
2. Select the old computer in the sidebar. It is greyed out.
3. Choose Show Details, then Report as Unusable.
4. Say that the environment was lost, and submit.

The publisher of each product has to approve the request before the activations return to your account, so it can take a few business days. If it stays pending, contact the publisher. The same applies when a reinstall makes this computer look like a different machine.

## Why it needs its own runtime

PACE's installer fails on stock Wine for two reasons, and `plugg-1` carries a source fix for each. [The runtime page](../runtime.md) explains how to get it or build it yourself.

**Windows version.** A managed custom action in the MSI runs inside `rundll32.exe` and sees Windows 6.2, so the installer stops at its launch conditions. Windows' own rundll32 declares the Windows versions it supports in a manifest. The patch gives Wine's rundll32 the same manifest, and code it hosts then sees 10.0. [Patch 0001](../../patches/wine/0001-rundll32-Declare-supported-Windows-versions-in-a-man.patch).

**Service failure actions.** WiX queries `SERVICE_CONFIG_FAILURE_ACTIONS` to preserve a service's recovery settings. Wine's `QueryServiceConfig2W` returns `ERROR_INVALID_LEVEL` for it, which the installer reports as `0x8007007c` before rolling back. The patch makes Wine's service manager store and report failure actions in the registry values Windows uses. Wine still doesn't restart a crashed service. The settings are stored, not acted on. [Patch 0002](../../patches/wine/0002-services-Store-and-report-service-failure-actions.patch).

The fixtures in [diagnostics/msi-version](../../diagnostics/msi-version/) and [diagnostics/service-config](../../diagnostics/service-config/README.md) reproduce both problems without any vendor software.

## What has been checked

1. Clean install in a fresh prefix with the unmodified MSI on `plugg-1`, and on `plugg-2` through `ilok create`. Done. The service is registered with its failure actions stored as Windows keeps them. On the stock runtime the same MSI rolls back.
2. Service configuration without removing any vendor check. Done, for installation.
3. The PACE service starts, iLok License Manager signs in and activates. Done on `plugg-1`. Done on `plugg-2` with Pulsar Audio W495 (2026-10-31), without playing the plug-in.
4. UA Connect recognises PACE 6.0.1. Done.
5. An activated plug-in through a service restart, a reboot and a saved project. Partly. Plug-ins open and play in Bitwig. Reboot persistence and project recall are not recorded yet.
6. Mono instead of Microsoft .NET. Not tested.
7. Updating PACE, rolling back, and more vendors. Not tested.

## Limits

- Automatic PACE provisioning from a recipe stays off. `plugg.pace-license-support@1` in the catalogue documents the requirement and cannot install anything. Creating or joining the iLok environment goes through `plugg ilok` only.
- Plugg keeps vendor logs, cached installers, credentials and account state out of Git.
- An environment is not a security sandbox. Everything installed in the iLok environment shares one Windows prefix.
