import { useState } from "react";

const KEY = "cp_visited";

function isFirstVisit(): boolean {
  try {
    if (localStorage.getItem(KEY)) return false;
    localStorage.setItem(KEY, "1");
    return true;
  } catch {
    return true;
  }
}

export default function ColdStartBanner() {
  const [show, setShow] = useState(isFirstVisit);
  if (!show) return null;
  return (
    <div className="cold-start-banner">
      <span>
        First time here? The backend runs on a free tier and may take up to 60 seconds
        to wake up on your first action — thanks for your patience.
      </span>
      <button onClick={() => setShow(false)}>×</button>
    </div>
  );
}
