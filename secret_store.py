"""Passwords for services of the user (from 2.17.0): they stay in the key store of the operating system, Credential Manager on Windows and
Keychain on macOS. They are never written to a file, a backup or a log.

The store is named explicitly. The package keyring could otherwise be configured to use one that writes plain text.
On other systems, where only the tests run, a password lives until the app is closed.
"""
import sys

SERVICE = "work/place "
_memory = {}


class Unavailable(Exception):
    """The key store cannot be used. The text is meant for people."""


class _Memory:
    def get_password(self, service, user):
        return _memory.get((service, user))

    def set_password(self, service, user, password):
        _memory[(service, user)] = password

    def delete_password(self, service, user):
        _memory.pop((service, user), None)


def _store():
    try:
        if sys.platform == "win32":
            from keyring.backends.Windows import WinVaultKeyring
            return WinVaultKeyring()
        if sys.platform == "darwin":
            from keyring.backends.macOS import Keyring
            return Keyring()
    except ImportError:
        raise Unavailable("Der Zugriff auf den Schlüsselspeicher fehlt. Bitte die Installation erneut ausführen.")
    return _Memory()


def _call(what, *args):
    store = _store()
    try:
        return getattr(store, what)(*args)
    except Exception as ex:          # locked, refused by the user or by the company: the text of the system may name the account, so only its kind
        raise Unavailable("Der Schlüsselspeicher des Betriebssystems antwortet nicht (%s)." % type(ex).__name__)


def get(name, user):
    return _call("get_password", SERVICE + name, user) or ""


def put(name, user, password):
    _call("set_password", SERVICE + name, user, password)


def remove(name, user):
    if get(name, user):
        _call("delete_password", SERVICE + name, user)
