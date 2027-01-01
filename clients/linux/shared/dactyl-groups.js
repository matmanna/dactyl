import { appHome, setShared } from "herdr";
import { editJson } from "./dactyl-save.js";

export const groupsFile = () => `${appHome()}/dactyl/groups.json`;

export async function editGroups(change) {
  await editJson(groupsFile(), (data) => {
    const g = Array.isArray(data?.list) ? { ...data, of: data.of ?? {} } : { list: [], of: {} };
    change(g);
    return g;
  });
  setShared("dactyl.groups.rev", Date.now());
}

// group is null for a session that leaves its group
export function regroup(g, space, group) {
  if (group) g.of[space] = group;
  else delete g.of[space];
}
