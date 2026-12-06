const ID_KEY = "panache_user_id";
const NAME_KEY = "panache_user_name";

export function getUser(): { id: string; name: string } | null {
  const id = localStorage.getItem(ID_KEY);
  if (!id) return null;
  return { id, name: localStorage.getItem(NAME_KEY) || id };
}

export function createUser(name: string): { id: string; name: string } {
  const slug =
    name
      .toLowerCase()
      .normalize("NFKD")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 40) || "guest";
  const id = `${slug}-${crypto.randomUUID().slice(0, 4)}`;
  localStorage.setItem(ID_KEY, id);
  localStorage.setItem(NAME_KEY, name.trim());
  return { id, name: name.trim() };
}

export function forgetUser() {
  localStorage.removeItem(ID_KEY);
  localStorage.removeItem(NAME_KEY);
}
