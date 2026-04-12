#!/usr/bin/env python3

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GObject, Nautilus, Gtk, GLib


class AmcAccels(GObject.GObject, Nautilus.MenuProvider):
  def __init__(self):
    super().__init__()
    GLib.timeout_add(500, self._install_accels)

  def _action_candidates(self, suffix):
    if suffix == "OpenPath":
      return ["app.amc-open"]
    if suffix == "OpenMetadataEditorPath":
      return ["app.amc-open-metadata-editor"]
    if suffix == "TrashPath":
      return ["app.amc-trash"]
    return []

  def _install_accels(self):
    app = Gtk.Application.get_default()
    if app is None:
      return True

    open_actions = self._action_candidates("OpenPath")
    metadata_actions = self._action_candidates("OpenMetadataEditorPath")
    trash_actions = self._action_candidates("TrashPath")

    for action in open_actions:
      app.set_accels_for_action(action, ["<Control><Alt>o"])
    for action in metadata_actions:
      app.set_accels_for_action(action, ["<Control><Alt>m"])
    for action in trash_actions:
      app.set_accels_for_action(action, ["Delete"])

    print("AMC accels configured:", app.get_actions_for_accel("<Control><Alt>o"), app.get_actions_for_accel("<Control><Alt>m"), app.get_actions_for_accel("Delete"))
    return False

  def get_file_items(self, files):
    return []

  def get_background_items(self, current_folder):
    return []
