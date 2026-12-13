import React from "react";
// Decorative, 24-unit outline icons. The containing control supplies the accessible name.
const paths = {
  computer:"M3 4H21V17H3Z M8 21H16 M12 17V21", folder:"M3 5H10L12 7H21V20H3Z", activity:"M3 12H7L10 4L14 20L17 12H21", settings:"M10 2H14L15 5L18 4L20 6L19 9L22 10V14L19 15L20 18L18 20L15 19L14 22H10L9 19L6 20L4 18L5 15L2 14V10L5 9L4 6L6 4L9 5Z M15 12A3 3 0 1 1 9 12A3 3 0 1 1 15 12",
  menu:"M4 6H20 M4 12H16 M4 18H20", close:"M6 6L18 18 M18 6L6 18",
  chat:"M4 4H20V16H10L4 21V4Z", plug:"M8 3V8 M16 3V8 M6 8H18V12A6 6 0 0 1 6 12V8Z M12 18V22",
  user:"M12 3A4 4 0 1 0 12 11A4 4 0 1 0 12 3 M4 21V19A8 8 0 0 1 20 19V21",
  plus:"M12 5V19 M5 12H19",search:"M10.5 3A7.5 7.5 0 1 0 10.5 18A7.5 7.5 0 1 0 10.5 3 M16 16L21 21",
  edit:"M12 4H5A1 1 0 0 0 4 5V19A1 1 0 0 0 5 20H19A1 1 0 0 0 20 19V12 M14 6L18 10 M10 14L11 9L18 2L22 6L15 13L10 14Z",
  sun:"M12 7A5 5 0 1 0 12 17A5 5 0 1 0 12 7 M12 2V4 M12 20V22 M2 12H4 M20 12H22 M5 5L6.5 6.5 M17.5 17.5L19 19 M5 19L6.5 17.5 M17.5 6.5L19 5",
  moon:"M20.5 15.5A9 9 0 0 1 8.5 3.5A9 9 0 1 0 20.5 15.5Z",
  check:"M5 12L10 17L19 7",send:"M12 20V4 M5 11L12 4L19 11",panel:"M3 4H21V20H3Z M9 4V20",
  shield:"M12 3L21 7V12C21 17 17 21 12 23C7 21 3 17 3 12V7Z M8 12L11 15L16 10",
  idea:"M9 18H15 M10 22H14 M8 14C3 8 8 3 12 3S21 8 16 14L15 16H9Z",
  plan:"M4 5H20V20H4Z M8 3V7 M16 3V7 M8 11H16 M8 15H13",
  tasks:"M8 4H5V21H19V4H16 M8 2H16V6H8Z M8 12L10 14L14 10 M8 17H16",
  file:"M5 3H14L19 8V21H5Z M14 3V8H19 M8 12H16 M8 16H16",
  globe:"M12 2A10 10 0 1 0 12 22A10 10 0 1 0 12 2 M2 12H22 M12 2C6 7 6 17 12 22 M12 2C18 7 18 17 12 22",
  copy:"M8 8H20V21H8Z M16 8V3H3V16H8",
  image:"M3 3H21V21H3Z M3 17L9 11L14 16L17 13L21 17 M16 7A1.5 1.5 0 1 0 13 7A1.5 1.5 0 1 0 16 7", video:"M3 5H21V19H3Z M10 8L16 12L10 16Z", audio:"M3 10V14 M7 6V18 M12 3V21 M17 7V17 M21 10V14", sheet:"M4 3H20V21H4Z M4 9H20 M4 15H20 M12 9V21", slide:"M3 3H21V17H3Z M12 17V21 M8 21H16 M7 7H17 M7 11H14", code:"M8 5L2 12L8 19 M16 5L22 12L16 19 M14 3L10 21",
  tools:"M4 4H10V10H4Z M14 4H20V10H14Z M4 14H10V20H4Z M14 14H20V20H14Z"
};
export function UiIcon({name,className="",size=20}) {
  return <svg className={`dz-ui-icon ${className}`} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d={paths[name]}/></svg>;
}

/** Provider identity is presentation-only: no external URL, permission or discovery. */
const providerLabels = Object.freeze({googlegmail:"Gmail",googledrive:"Google Drive",googledocs:"Google Docs",googlesheets:"Google Sheets",googleslides:"Google Slides",googlecalendar:"Google Calendar",googlepeople:"Google Contacts",googletasks:"Google Tasks",googlechat:"Google Chat",github:"GitHub",linear:"Linear",notion:"Notion",slack:"Slack"});
// Local, service-specific pictograms: no third-party image request or account data.
const googleMarks = Object.freeze({googlegmail:["#b3261e","M3 6L12 13L21 6 M3 6V19H21V6"],googledrive:["#137333","M12 3L22 20H2L12 3 M7 12L11 20 M17 12H7"],googledocs:["#1967d2","M6 3H14L19 8V21H6Z M14 3V8H19 M9 12H16 M9 16H16"],googlesheets:["#137333","M5 3H19V21H5Z M5 9H19 M5 15H19 M12 9V21"],googleslides:["#ad6800","M5 3H19V21H5Z M8 9H16V16H8Z"],googlecalendar:["#1967d2","M4 5H20V21H4Z M8 2V7 M16 2V7 M4 10H20 M8 14H10 M14 14H16 M8 18H10"],googlepeople:["#1967d2","M12 3A4 4 0 1 0 12 11A4 4 0 1 0 12 3 M4 21V19A8 8 0 0 1 20 19V21"],googletasks:["#1967d2","M4 12L9 17L20 6 M12 3A9 9 0 1 0 21 12"],googlechat:["#137333","M3 4H21V17H10L3 22Z M7 9H17 M7 13H14"]});
export function providerName(id) {
  return Object.hasOwn(providerLabels,id)?providerLabels[id]:String(id||"").split(/[-_]/).map(v=>v.charAt(0).toUpperCase()+v.slice(1)).join(" ");
}
export function ProviderIcon({provider,size=20}) {
  const mark=Object.hasOwn(googleMarks,provider)?googleMarks[provider]:null;
  if(mark)return <svg className="dz-ui-icon dz-provider-brand" data-provider-brand={provider} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={mark[0]} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false"><path d={mark[1]}/></svg>;
  if(provider!=="github")return <UiIcon name="plug" size={size}/>;
  return <svg className="dz-ui-icon dz-provider-brand" data-provider-brand="github" width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false"><path d="M12 .75a11.25 11.25 0 0 0-3.56 21.92c.56.1.77-.24.77-.54v-2.08c-3.13.68-3.79-1.33-3.79-1.33-.51-1.3-1.25-1.65-1.25-1.65-1.02-.7.08-.69.08-.69 1.13.08 1.73 1.16 1.73 1.16 1 1.72 2.63 1.22 3.27.93.1-.73.39-1.22.71-1.5-2.5-.28-5.13-1.25-5.13-5.56 0-1.23.44-2.23 1.16-3.02-.12-.28-.5-1.43.11-2.98 0 0 .95-.3 3.09 1.15a10.8 10.8 0 0 1 5.63 0c2.15-1.45 3.09-1.15 3.09-1.15.62 1.55.23 2.7.12 2.98.72.79 1.15 1.79 1.15 3.02 0 4.32-2.64 5.27-5.15 5.55.4.35.76 1.03.76 2.08v3.09c0 .3.2.65.77.54A11.25 11.25 0 0 0 12 .75Z"/></svg>;
}
