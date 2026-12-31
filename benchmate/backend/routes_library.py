"""The library routes: coffees (beans), milk, gear, and the generated profiles. (split out of server.py in 1.5.22).

A mixin of the request handler: its methods are routed from the tables at the end of server.py, by name."""
from __future__ import annotations

import bean_ai
import bean_import
import equipment_store
import milk_logo
import milk_store
from common import NotFound, _json_file
from generated_profiles import delete_generated_profile, list_generated_profiles, rename_generated_profile, save_generated_profile
from pathlib import Path
from profile_library import library
from urllib.parse import unquote


class LibraryRoutes:
    def get_generated_profiles(self, _):
        return list_generated_profiles(self.server.generated_profiles_dir)

    def get_profile_library(self, _):
        return library(self.server.profiles_dir, self.server.generated_profiles_dir)

    def get_generated_profile(self, rest):
        name = Path(unquote(rest)).name
        if not name:
            raise NotFound('not found')
        return _json_file(self.server.generated_profiles_dir / name)

    def get_beans(self, _):
        return bean_import.list_beans(self.server.beans_dir)

    def get_milk(self, _):
        return milk_store.overview(self.server.data_dir)

    # Gear (equipment_store.py): see post_equipment_item below
    def get_equipment(self, _):
        return equipment_store.overview(self.server.data_dir)

    def get_milk_shots(self, _):
        return {'shots': milk_store.shot_drinks(self.server.data_dir), 'presets': milk_store.load_presets(self.server.data_dir),
                'brands': milk_store.brands(self.server.data_dir),
                'costs': milk_store.shot_costs(self.server.data_dir)}

    def get_beans_meta(self, _):
        return bean_import.library_meta()

    def get_bean(self, rest):
        return bean_import.load_bean(self.server.beans_dir, unquote(rest))

    def post_bean_import(self, body):
        # Reads a public roaster page (or pasted text); nothing is stored until /api/beans.
        return bean_import.import_bean(body.get('url'), body.get('text'))

    def post_bean_reread(self, body):
        # Re-read with Gemini (a saved coffee's editor, on request): the coffee as the editor holds it and its product
        # page to Google Gemini, the coffee in English back; the page compares it field by field. Nothing is stored here.
        return bean_ai.reread(body.get('bean'), body.get('text'))

    def post_bean(self, body):
        return bean_import.save_bean(self.server.beans_dir, body.get('bean'), require_bag_weights=True)

    def post_bean_notes_english(self, body):
        # Translate to English (the Beans editor, on request): the coffee's tasting-note texts (and nothing else) to the AI of
        # Settings -> AI, the notes in English back. Nothing is stored here; the editor keeps them until Save.
        return bean_ai.translate_notes(body.get('notes'))

    def post_beans_import_json(self, body):
        # a JSON file of this app's coffees (Beans -> Import): new ones are added, existing ones kept
        return bean_import.import_beans(self.server.beans_dir, body.get('beans'))

    # -- Milk inventory (milk_store.py): cartons, drinks, presets; nothing reaches the machine ------------------------------
    def post_milk_carton(self, body):
        return milk_store.save_carton(self.server.data_dir, body)

    def post_milk_open(self, body):
        return milk_store.open_carton(self.server.data_dir, body.get('id'))

    def post_milk_seal(self, body):
        return milk_store.seal_carton(self.server.data_dir, body.get('id'))

    def post_milk_empty(self, body):
        return milk_store.empty_carton(self.server.data_dir, body.get('id'))

    def post_milk_left(self, body):
        # the milk left in an open carton, typed by hand (not a drink)
        return milk_store.set_carton_left(self.server.data_dir, body.get('id'), body.get('left_ml'))

    def post_milk_consume(self, body):
        return milk_store.consume(self.server.data_dir, str(body.get('drink') or ''), body.get('ml'))

    def post_milk_shot(self, body):
        # a drink on a shot (Shot viewer): kept here only, never written to the GaggiMate
        # open_new: true = open the next sealed carton if the milk runs out, false = do not (the rest is no milk), absent = ask first
        # ({needs_new_carton: {name, remaining_ml, cartons: [the sealed ones]}} and nothing is changed); carton_id = the sealed carton to open
        open_new = body.get('open_new')
        try:
            return milk_store.set_shot_drink(self.server.data_dir, body.get('shot_id'), body.get('shot_ts'), body.get('drink') or None, body.get('milk') or None,
                                             body.get('ml'), open_new if isinstance(open_new, bool) else None, str(body.get('carton_id') or ''))
        except milk_store.NewCartonNeeded as ask:
            return {'needs_new_carton': ask.info}

    def post_milk_logo_find(self, body):
        # Find a logo with AI (a carton's dialog, on request): the milk's name to Gemini + Google Search, the brand's website read; candidates back, nothing stored.
        return milk_logo.find(body.get('name'), body.get('url'))

    def post_milk_logo(self, body):
        return milk_store.save_logo(self.server.data_dir, body.get('name'), body.get('image'))

    def delete_milk_logo(self, rest):
        return milk_store.delete_logo(self.server.data_dir, unquote(rest))

    def post_milk_presets(self, body):
        return {'presets': milk_store.save_presets(self.server.data_dir, body.get('presets'))}

    # -- Gear (equipment_store.py): grinders, baskets, puck screens; nothing reaches the machine ------------------------------
    def post_equipment_item(self, body):
        return equipment_store.save_item(self.server.data_dir, body)

    def post_equipment_import(self, body):
        return equipment_store.import_items(self.server.data_dir, body)

    def post_equipment_active(self, body):
        return equipment_store.set_active(self.server.data_dir, body.get('kind'), body.get('id'))

    def delete_equipment_item(self, rest):
        return equipment_store.delete_item(self.server.data_dir, unquote(rest))

    def delete_milk_carton(self, rest):
        return milk_store.delete_carton(self.server.data_dir, unquote(rest))

    def delete_milk_drink(self, rest):
        return milk_store.undo_drink(self.server.data_dir, unquote(rest))

    def post_generated_profile(self, body):
        return save_generated_profile(self.server.generated_profiles_dir, body.get('filename'), body.get('profile'))

    def post_generated_rename(self, body):
        return rename_generated_profile(self.server.generated_profiles_dir, body.get('from'), body.get('to'))

    def delete_bean(self, rest):
        return bean_import.delete_bean(self.server.beans_dir, unquote(rest))

    def delete_generated(self, rest):
        return delete_generated_profile(self.server.generated_profiles_dir, rest)  # it unquotes the name itself
