"""Exhaustive tests for .desktop Exec= parser and idempotent patcher."""

from __future__ import annotations

import unittest

from imedoc.desktop import ExecPatchSpec, exec_needs_patch, patch_desktop_content, patch_exec_value
from tests.fixtures import SAMPLE_CHROME_DESKTOP, SAMPLE_VSCODE_DESKTOP, SAMPLE_WECHAT_DESKTOP


class TestDesktopPatcher(unittest.TestCase):
    def test_inject_wayland_flags_before_field_codes(self) -> None:
        spec = ExecPatchSpec(
            env_vars={},
            cli_flags=("--ozone-platform-hint=auto", "--enable-wayland-ime", "--wayland-text-input-version=3"),
        )
        patched = patch_exec_value("/usr/share/code/code %F", spec)
        self.assertEqual(
            patched,
            "/usr/share/code/code --ozone-platform-hint=auto --enable-wayland-ime --wayland-text-input-version=3 %F",
        )
        # Strict idempotency
        self.assertEqual(patch_exec_value(patched, spec), patched)

    def test_gnome_fcitx5_replaces_conflicting_wayland_flags_with_x11(self) -> None:
        spec = ExecPatchSpec(
            env_vars={"XMODIFIERS": "@im=fcitx", "GTK_IM_MODULE": "fcitx", "QT_IM_MODULE": "fcitx"},
            cli_flags=("--ozone-platform=x11",),
            remove_flag_prefixes=(
                "--ozone-platform",
                "--ozone-platform-hint",
                "--enable-wayland-ime",
                "--wayland-text-input-version",
            ),
        )
        raw = "/usr/share/code/code --ozone-platform=wayland --enable-wayland-ime %F"
        patched = patch_exec_value(raw, spec)
        self.assertIn("env XMODIFIERS=@im=fcitx GTK_IM_MODULE=fcitx QT_IM_MODULE=fcitx", patched)
        self.assertIn("--ozone-platform=x11", patched)
        self.assertNotIn("--enable-wayland-ime", patched)
        self.assertTrue(patched.endswith(" %F"))
        self.assertEqual(patch_exec_value(patched, spec), patched)

    def test_preserves_unrelated_env_vars_and_quoted_paths(self) -> None:
        spec = ExecPatchSpec(
            env_vars={"QT_IM_MODULE": "fcitx", "XMODIFIERS": "@im=fcitx"},
        )
        raw = 'env QT_SCALE_FACTOR=1.5 "/opt/My App/bin/app" --foo %U'
        patched = patch_exec_value(raw, spec)
        self.assertIn("QT_SCALE_FACTOR=1.5", patched)
        self.assertIn("QT_IM_MODULE=fcitx", patched)
        self.assertIn("XMODIFIERS=@im=fcitx", patched)
        self.assertIn('"/opt/My App/bin/app"', patched)
        self.assertTrue(patched.endswith("--foo %U"))
        self.assertEqual(patch_exec_value(patched, spec), patched)

    def test_patches_all_desktop_actions_and_preserves_wmclass(self) -> None:
        spec = ExecPatchSpec(
            env_vars={},
            cli_flags=("--ozone-platform-hint=auto", "--enable-wayland-ime"),
        )
        self.assertTrue(exec_needs_patch(SAMPLE_VSCODE_DESKTOP, spec))
        patched = patch_desktop_content(SAMPLE_VSCODE_DESKTOP, spec)
        self.assertIn("StartupWMClass=com.microsoft.VSCode", patched)
        self.assertEqual(patched.count("--enable-wayland-ime"), 2)
        self.assertFalse(exec_needs_patch(patched, spec))

    def test_chrome_multi_action_and_wechat_env(self) -> None:
        chrome_spec = ExecPatchSpec(env_vars={}, cli_flags=("--enable-wayland-ime",))
        patched_chrome = patch_desktop_content(SAMPLE_CHROME_DESKTOP, chrome_spec)
        self.assertEqual(patched_chrome.count("--enable-wayland-ime"), 2)
        self.assertIn("--incognito --enable-wayland-ime", patched_chrome)

        wechat_spec = ExecPatchSpec(
            env_vars={"XMODIFIERS": "@im=fcitx", "QT_IM_MODULE": "fcitx", "GTK_IM_MODULE": "fcitx"}
        )
        patched_wechat = patch_desktop_content(SAMPLE_WECHAT_DESKTOP, wechat_spec)
        self.assertIn("Exec=env XMODIFIERS=@im=fcitx QT_IM_MODULE=fcitx GTK_IM_MODULE=fcitx /usr/bin/wechat %U", patched_wechat)
        self.assertFalse(exec_needs_patch(patched_wechat, wechat_spec))

    def test_flatpak_env_injection_and_desktop_entry_dollar_escaping(self) -> None:
        # Flatpak apps must receive --env=KEY=VAL inside `flatpak run`, not outer host `env`
        fp_raw = "/usr/bin/flatpak run --branch=stable --arch=x86_64 --command=wechat com.tencent.WeChat @@u %U @@"
        spec = ExecPatchSpec(env_vars={"XMODIFIERS": "@im=fcitx", "QT_IM_MODULE": "fcitx"})
        fp_patched = patch_exec_value(fp_raw, spec)
        self.assertTrue(fp_patched.startswith("/usr/bin/flatpak run --env=XMODIFIERS=@im=fcitx --env=QT_IM_MODULE=fcitx "))
        self.assertTrue(fp_patched.endswith("com.tencent.WeChat @@u %U @@"))
        self.assertEqual(patch_exec_value(fp_patched, spec), fp_patched)

        # Single-quoted shell arguments containing $HOME and `cmd` must escape $ and ` inside double quotes idempotently
        tricky = "/bin/sh -c 'FOO=$HOME/bar `uname` exec /opt/app' %U"
        tricky_patched = patch_exec_value(tricky, ExecPatchSpec(env_vars={"QT_IM_MODULE": "fcitx"}))
        self.assertIn('\\"FOO=\\$HOME/bar"' if False else '"FOO=\\$HOME/bar \\`uname\\` exec /opt/app"', tricky_patched)
        self.assertEqual(patch_exec_value(tricky_patched, ExecPatchSpec(env_vars={"QT_IM_MODULE": "fcitx"})), tricky_patched)


if __name__ == "__main__":
    unittest.main()
