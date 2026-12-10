# Changelog

Each release's full notes are in [packaging/release-notes](packaging/release-notes/) and on the [releases page](https://github.com/oikoaudio/plugg/releases). The [ROADMAP](ROADMAP.md) lists what works, what comes next and what this project does not claim.

## 0.3.1

- The environment cogwheel offers **Uninstall plug-ins…**, including hidden plug-ins and expired trials. It uses the product's registered uninstaller in the existing environment. MSI products use Plugg's confirmation and progress window, with cancellation and logs, instead of the vendor's setup wizard. Removed plug-ins leave the library without probing other products for activation.

## 0.3.0

- New libraries use the `plugg-2` runtime. Plugg downloads and assembles it during setup, so Kontakt 8 and `plugg ilok create` need no runtime commands. If the download fails, setup stops with an error. Existing libraries keep what they have.
- iLok sign-in and activation work on `plugg-2`, tested with one plug-in. Nobody has played an activated plug-in on it yet.
- `plugg prepare` sets up the runtime that environments use. It used to download a Wine build no new environment uses, and it failed on an empty cache.

## 0.2.3

- Kontakt 8 installs on the new `plugg-2` runtime, which fixes a Wine bug that damaged the installer's large MSI. Native Access used to report success with nothing installed.
- A plug-in no longer fails to load because the host that started its environment's session has ended and its folder has gone. Existing environments need `plugg environment update-launcher`.
- Closing Native Access no longer fails with "Another runtime is still using this vendor environment" while Wine is exiting.
- `plugg ilok create` accepts `plugg-2`. Sign-in and activation are not tested on it yet.
- Plugg detects a DAW by the Windows plug-ins it has loaded, not by its name, so any DAW is covered and an idle DAW no longer blocks anything. The drop area shows a note while plug-ins are loaded.

## 0.2.2

- Arturia Software Center no longer crashes while it synchronizes licences. 0.2.1's workaround for Wine's UI Automation did not take effect for the Software Center.

## 0.2.1

- Arturia Software Center installs from its exact installer, and Arturia's plug-ins open and close their editors without crashing the DAW.
- Deleting an environment works in cases where it was refused or failed: while its plug-in session was idle, when it held only unlicensed products, and when its licence record could not be read.
- A plain installer that fails before it runs no longer leaves its environment behind.
- The runtime selected for new environments is never offered for reclaim.
- The docs and the delete dialog say that a lost iLok machine can be recovered, slowly, and that recovery points go with a deleted environment.

## 0.2.0

- Plug-ins can be published as VST2 and CLAP as well as VST3, chosen under Settings. VST2 goes to `~/.vst/plugg` and CLAP to `~/.clap/plugg`.
- An installer that installs only its vendor's app, such as Plugin Alliance's Installation Manager, gets that app on the vendor's row. When Plugg is not sure which program is the app, it asks.
- **Change app…** replaces an app Plugg attached, such as a setup program's repair copy that 0.1.0 could attach.
- Dropping a file from Dolphin on Wayland works, and Help warns about Cytomic plug-ins that cannot be authorised yet.

## 0.1.0

The first release: one Windows environment per vendor, vendor apps opened from the library, a shared iLok environment, licence safety checks and help in the app. Packages for Ubuntu and Debian, Fedora and Arch.
