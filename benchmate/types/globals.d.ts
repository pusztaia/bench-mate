// What the classic scripts put on window, for `// @ts-check` (jsconfig.json). Types only: nothing here is served or run.
declare var gmTheme: any;
declare var gmConfirm: any;
declare var gmToast: any;
declare var gmOfflineIcon: any;
declare var gmMachineCheck: any;
declare var gmMachinePaint: any;
declare var gmOpenSettings: any;
declare var gmSpinner: any;
declare var gmVarieties: any;
declare var gmWater: any;
declare var gmFlavor: any;
declare var gmBtnIcons: any;
declare var gmPidFold: any;
declare var gmDiagnoseSum: undefined | ((id: string, text: string) => void);
declare var gmSuggestRender: any;
declare var gmProfilesReload: any;
declare var gmShell: any;
declare var GaggiMateBeanMerge: any;
declare var GaggiMateInventory: any;
declare var GaggiMateProfileEngine: any;
declare var GaggiMateProfileLibrary: any;
declare var GaggiMateUrlShot: any;

// DOM lookups return the base types (Element, HTMLElement, EventTarget); the pages know which element they have, so these
// members are allowed on any of them. A misspelled member is still reported.
interface EventTarget {
  value: any;
  disabled: any;
  dataset: any;
  close: any;
  showModal: any;
  open: any;
  checked: any;
  hidden: any;
  focus: any;
  files: any;
  id: any;
  matches: any;
  classList: any;
  selectedOptions: any;
  href: any;
  title: any;
  placeholder: any;
  setCustomValidity: any;
  select: any;
  options: any;
  min: any;
  max: any;
  checkValidity: any;
  add: any;
  querySelector: any;
  click: any;
  tabIndex: any;
  style: any;
  offsetWidth: any;
  offsetLeft: any;
  setAttribute: any;
  closest: any;
}
interface ParentNode { classList: any; }

// the UMD guards of the files Node also loads
declare var module: any;
declare var require: any;

// profile-page.js is a classic script; the generator's modules read these from it
declare var $: any;
declare var state: any;
declare var escapeHtml: any;
declare var setStatus: any;
declare var slugify: any;
declare var populateControls: any;
declare var syncIdentity: any;
declare var renderAll: any;
declare var loadMachineProfiles: any;
declare var fmtModified: any;
declare var saveCopy: any;
declare var selectMachineProfile: any;
declare var openMachineProfileEditor: any;
declare var openProfileEditor: any;
declare var sendSavedProfile: any;
declare var downloadSavedProfile: any;
declare var deleteMachineProfile: any;
declare var deleteSavedProfile: any;
declare var showEditor: any;
declare var buildCurveFromJsonPhases: any;

interface Event { detail: any; }  // every custom event here is read as a plain Event
interface Function { t: any; timer: any; }  // a debounce timer kept on its own function
