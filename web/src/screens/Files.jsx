// The files that have been added: what each covers and holds, and a way to take an account's
// newest file back out. Older files have no Remove, because later ones were checked against them.
import { useState } from "react";
import { get, send } from "../api.js";
import Loading from "../components/Loading.jsx";
import Problem from "../components/Problem.jsx";
import { shortDate } from "../money.js";
import useLoad from "../useLoad.js";

const KIND = { statement: "Statement", activity: "Recent activity" };
const charges = (n) => `${n} ${n === 1 ? "charge" : "charges"}`;

export default function Files() {
  const { data, error, retry } = useLoad(() => get("files"), []);
  const [fresh, setFresh] = useState(null); // the list after a removal
  const [asking, setAsking] = useState(null); // id of the file being confirmed
  const [busy, setBusy] = useState(false);
  const [said, setSaid] = useState("");

  if (error) return <Problem error={error} onRetry={retry} />;
  if (!data) return <Loading />;
  const files = fresh ?? data.files;

  const remove = async (f) => {
    setBusy(true);
    setSaid("");
    try {
      setFresh((await send("DELETE", `files/${f.id}`)).files);
      setSaid(`Removed ${f.name} and its ${charges(f.charges)}.`);
    } catch (e) {
      setSaid(e?.detail || "That did not remove.");
    }
    setAsking(null);
    setBusy(false);
  };

  return (
    <div className="screen">
      <a className="back" href="#/settings">‹ Settings</a>
      <h1>Files</h1>
      <section className="panel">
        <p className="small muted">Every file you have added, newest first. Only the newest file of each account can be removed.</p>
        {said && <p className="small" role="status">{said}</p>}
        {files.length === 0 ? <p>No files yet.</p> : (
          <ul className="plain files">
            {files.map((f) => (
              <li key={f.id}>
                <strong>{f.account_name}</strong>
                <span>{`${KIND[f.kind] ?? f.kind}, ${shortDate(f.period_start)} to ${shortDate(f.period_end)}`}</span>
                <span className="small muted">{`${charges(f.charges)} · added ${shortDate(f.received_at.slice(0, 10))} · ${f.name}`}</span>
                {f.removable && asking !== f.id && (
                  <button type="button" className="btn ghost" disabled={busy} aria-label={`Remove ${f.name} from ${f.account_name}`}
                    onClick={() => setAsking(f.id)}>Remove</button>
                )}
                {asking === f.id && (
                  <div className="note warn" role="note">
                    <p>{`Remove this file and its ${charges(f.charges)}? Categories you set on them go too. You can add the file again.`}</p>
                    <div className="group-actions">
                      <button type="button" className="btn" disabled={busy} onClick={() => remove(f)}>Yes, remove it</button>
                      <button type="button" className="btn ghost" disabled={busy} onClick={() => setAsking(null)}>Keep it</button>
                    </div>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
        <a className="btn ghost" href="#/add">Add a file</a>
      </section>
    </div>
  );
}
