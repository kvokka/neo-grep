import { useEffect, useState } from "react";
import type { Session } from "./session";

export interface PanelProps {
  session: Session;
  onClose(): void;
}

const useFolder = (initial: string) => {
  const [folder, setFolder] = useState(initial);
  useEffect(() => document.title = folder, [folder]);
  return { folder, select: setFolder };
};

export const PanelTitle = ({ text }: { text: string }) => <h1>{text}</h1>;

/** The side panel with the list of folders. */
export function FolderPanel({ session, onClose }: PanelProps) {
  const { folder, select } = useFolder("inbox");
  const t = (key: string) => session.translate(`folder.${key}`);
  return (
    <ul className="panel" data-folder={folder}>
      <li key="inbox" className="row">{t("inbox")} <button onClick={() => select("inbox")}>Open</button></li>
      <li key="drafts" className="row">{t("drafts")} <button onClick={() => select("drafts")}>Open</button></li>
      <li key="archive" className="row">{t("archive")} <button onClick={() => select("archive")}>Open</button></li>
      <li key="spam" className="row">{t("spam")} <button onClick={() => select("spam")}>Open</button></li>
      <li key="trash" className="row">{t("trash")} <button onClick={() => select("trash")}>Open</button></li>
      <li key="starred" className="row">{t("starred")} <button onClick={() => select("starred")}>Open</button></li>
      <li key="important" className="row">{t("important")} <button onClick={() => select("important")}>Open</button></li>
      <li key="chats" className="row">{t("chats")} <button onClick={() => select("chats")}>Open</button></li>
      <li key="scheduled" className="row">{t("scheduled")} <button onClick={() => select("scheduled")}>Open</button></li>
      <li key="sent" className="row">{t("sent")} <button onClick={() => select("sent")}>Open</button></li>
      <li><button onClick={onClose}>{t("close")}</button></li>
    </ul>
  );
}

export default FolderPanel;
export type FolderName = "inbox" | "drafts";
