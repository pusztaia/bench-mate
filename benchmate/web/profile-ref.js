// @ts-check
// A shot's profile_ref (the server resolved which version of which profile the shot was pulled with, profile_versions.py):
// the row a page can use as the shot's profile, and the quiet note for a profile that is not the current one.

/** { file, id, label } for the shot's profile, as the pages' own matching returns it; null without a profile_ref file. */
export function refRow(ref, shot) {
  if (!ref || !ref.file) return null;
  return { file: ref.file, id: shot?.shot?.profile_id ?? null, label: shot?.shot?.profile_name || '' };
}

/** What to say beside the profile name: '' for the current profile. */
export function refNote(ref) {
  if (!ref) return '';
  if (ref.deleted) return 'deleted from GaggiMate';
  return ref.current === false ? 'an earlier version of this profile' : '';
}
