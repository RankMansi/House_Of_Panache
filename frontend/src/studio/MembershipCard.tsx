import { motion } from "framer-motion";
import { useState } from "react";
import { Link } from "react-router-dom";
import { createUser } from "../lib/user";

export default function MembershipCard({ onAdmit }: { onAdmit: (user: { id: string; name: string }) => void }) {
  const [name, setName] = useState("");
  const [admitted, setAdmitted] = useState<{ id: string; name: string } | null>(null);

  function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim() || admitted) return;
    const user = createUser(name);
    setAdmitted(user);
    setTimeout(() => onAdmit(user), 1100);
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
      <motion.form
        onSubmit={submit}
        initial={{ y: 30, opacity: 0, rotate: -2 }}
        animate={{ y: 0, opacity: 1, rotate: -1 }}
        className="sheet relative w-full max-w-md p-8"
      >
        <div className="absolute left-6 top-0 h-6 w-10 -translate-y-1/2 bg-paper-deep/80 shadow" aria-hidden />
        <p className="label text-center text-oxblood">House of Panache · Atelier</p>
        <h1 className="mt-2 text-center font-display text-3xl font-black">Membership Card</h1>
        <div className="rule-double my-4" />
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 font-mono text-xs">
          <dt className="text-ink-soft">No.</dt>
          <dd>{admitted ? admitted.id : "pending"}</dd>
          <dt className="text-ink-soft">Issued</dt>
          <dd>{new Date().toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" })}</dd>
          <dt className="text-ink-soft">Privileges</dt>
          <dd>10 hangers · unlimited fittings</dd>
        </dl>
        <label className="mt-6 block">
          <span className="label text-[0.62rem]">Name on the card</span>
          <input
            autoFocus
            className="field mt-1 font-display text-2xl italic"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Your name"
            maxLength={40}
            disabled={!!admitted}
          />
        </label>
        <p className="mt-2 font-serif text-sm italic text-ink-soft">
          No password. Your card number is kept in this browser and holds your closet, preferences and notes.
        </p>
        <div className="mt-6 flex items-center justify-between">
          <Link to="/" className="label text-[0.62rem] underline underline-offset-4">
            ← Back to the Gazette
          </Link>
          <button type="submit" disabled={!name.trim() || !!admitted} className="stamp stamp-solid text-xs disabled:opacity-40">
            Issue my card
          </button>
        </div>
        {admitted && (
          <motion.div
            initial={{ scale: 2.2, opacity: 0, rotate: -30 }}
            animate={{ scale: 1, opacity: 1, rotate: -14 }}
            transition={{ type: "spring", stiffness: 420, damping: 16 }}
            className="pointer-events-none absolute right-8 top-24 rounded-full border-4 border-oxblood px-5 py-3 font-label text-2xl font-semibold uppercase tracking-[0.2em] text-oxblood/85"
          >
            Admitted
          </motion.div>
        )}
      </motion.form>
    </div>
  );
}
