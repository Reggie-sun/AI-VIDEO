import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { attachRunsMediaIndex, readExternalCatalogResponse, runsMediaContextNotice } from "./external-media-contract.js";
import { LIBRARY_WORKSPACE_PAGE_SIZE, includeLibraryTarget, libraryTargetFromSearch, libraryWorkspaceBatch, loadLibraryWorkspaces, splitLibraryWorkspaces } from "./library-load-contract.js";
import { useLibraryLiveUpdates } from "./library-live-updates.js";

async function readJson(url, signal) {
  const response = await fetch(url, { cache: "no-store", signal });
  const body = await response.json();
  if (!response.ok || body?.error || body?.status === "invalid") {
    throw new Error([body?.error?.message || "本地数据源不可用", body?.error?.code].filter(Boolean).join(" · "));
  }
  return body;
}

export function useLibraryData() {
  const [catalog, setCatalog] = useState({ workspaces: [] });
  const [referenceRevision, setReferenceRevision] = useState(0);
  const refreshReferences = useCallback(() => setReferenceRevision((value) => value + 1), []);
  const [details, setDetails] = useState({});
  const [external, setExternal] = useState(null);
  const [runsLoading, setRunsLoading] = useState(true);
  const [externalLoading, setExternalLoading] = useState(true);
  const [runsError, setRunsError] = useState("");
  const [externalError, setExternalError] = useState("");
  const [mediaIndex, setMediaIndex] = useState(null);
  const [indexLoading, setIndexLoading] = useState(false);
  const [indexNotice, setIndexNotice] = useState("尚未执行全量关联；未确认的 Runs 绑定保持未评估。");
  const indexEnabled = useRef(false);
  const target = useRef(libraryTargetFromSearch(typeof window === "undefined" ? "" : window.location.search));
  const workspaceLimit = useRef(LIBRARY_WORKSPACE_PAGE_SIZE);
  const requestedWorkspaces = useRef(new Set());
  const loadedWorkspaces = useRef(new Set());
  const indexRequest = useRef(null);
  const runsRequest = useRef(null);
  const externalRequest = useRef(null);
  const runsInFlight = useRef(false);
  const runsQueued = useRef(false);
  const runsReloadQueued = useRef(false);

  const refreshIndex = useCallback(async () => {
    indexEnabled.current = true;
    indexRequest.current?.abort();
    const controller = new AbortController();
    indexRequest.current = controller;
    setIndexLoading(true);
    setMediaIndex(null);
    try {
      const body = await readJson("/api/runs/media-context-index", controller.signal);
      if (!controller.signal.aborted) { setMediaIndex(body); setIndexNotice(runsMediaContextNotice(body)); }
    } catch (error) {
      if (!controller.signal.aborted) setIndexNotice(error.message);
    } finally { if (!controller.signal.aborted) setIndexLoading(false); }
  }, []);

  const refreshRuns = useCallback(async ({ reload = true } = {}) => {
    if (runsInFlight.current) {
      runsQueued.current = true;
      runsReloadQueued.current ||= reload;
      return;
    }
    runsInFlight.current = true;
    const controller = new AbortController();
    runsRequest.current = controller;
    setRunsLoading(true);
    setRunsError("");
    let reloadDetails = reload;
    try {
      do {
        runsQueued.current = false;
        runsReloadQueued.current = false;
        const body = await readJson("/api/runs", controller.signal);
        if (controller.signal.aborted) return;
        const all = includeLibraryTarget(body.workspaces || [], target.current.workspace);
        const { workspaces, history } = splitLibraryWorkspaces(all);
        setCatalog({ ...body, workspaces, history });
        const keys = new Set(all.map((item) => item.workspace));
        loadedWorkspaces.current = new Set([...loadedWorkspaces.current].filter((key) => keys.has(key)));
        const requested = new Set([...requestedWorkspaces.current, ...loadedWorkspaces.current]);
        const batch = libraryWorkspaceBatch(workspaces, workspaceLimit.current, requested);
        batch.push(...history.filter(({ workspace }) => workspace === target.current.workspace || requestedWorkspaces.current.has(workspace)));
        const pending = reloadDetails ? batch : batch.filter((item) => !loadedWorkspaces.current.has(item.workspace));
        const refreshing = new Set(pending.map((item) => item.workspace));
        setDetails((current) => Object.fromEntries(Object.entries(current).filter(([key]) => keys.has(key)).map(([key, value]) => [key, refreshing.has(key) ? { ...value, refreshing: true } : value])));
        await loadLibraryWorkspaces(pending, controller.signal, readJson, (workspace, result) => {
          loadedWorkspaces.current.add(workspace);
          setDetails((current) => ({ ...current, [workspace]: result }));
        });
        reloadDetails = runsReloadQueued.current;
      } while (runsQueued.current && !controller.signal.aborted);
    } catch (error) {
      if (!controller.signal.aborted) setRunsError(error.message);
    } finally {
      if (runsRequest.current === controller) {
        runsInFlight.current = false;
        if (!controller.signal.aborted) setRunsLoading(false);
      }
    }
  }, []);

  const loadMoreRuns = useCallback(() => {
    workspaceLimit.current += LIBRARY_WORKSPACE_PAGE_SIZE;
    return refreshRuns({ reload: false });
  }, [refreshRuns]);
  const loadWorkspace = useCallback((workspace) => {
    requestedWorkspaces.current.add(workspace);
    return refreshRuns({ reload: false });
  }, [refreshRuns]);

  const refreshExternal = useCallback(async ({ force = false } = {}) => {
    externalRequest.current?.abort();
    const controller = new AbortController();
    externalRequest.current = controller;
    setExternalLoading(true);
    setExternalError("");
    try {
      const response = await fetch(force ? "/api/external-media?refresh=1" : "/api/external-media", { cache: "no-store", signal: controller.signal });
      const body = await readExternalCatalogResponse(response);
      if (!controller.signal.aborted) setExternal(body);
    } catch (error) {
      if (!controller.signal.aborted) setExternalError(error.message);
    } finally {
      if (!controller.signal.aborted) setExternalLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshRuns();
    refreshExternal();
    return () => {
      runsRequest.current?.abort();
      runsInFlight.current = false;
      externalRequest.current?.abort();
      indexRequest.current?.abort();
    };
  }, [refreshRuns, refreshExternal]);
  const refreshRunsAndIndex = useCallback(() => Promise.all([refreshRuns(), ...(indexEnabled.current ? [refreshIndex()] : [])]), [refreshRuns, refreshIndex]);
  const connection = useLibraryLiveUpdates({ refreshRuns: refreshRunsAndIndex, refreshExternal, refreshReferences });
  // An explicitly opened historical record is available to inspection only.
  const loaded = useMemo(() => catalog.workspaces.flatMap(({ workspace }) => {
    const detail = details[workspace]?.detail;
    return detail ? [detail] : [];
  }), [catalog, details]);
  const enrichedExternal = useMemo(() => attachRunsMediaIndex(external, mediaIndex), [external, mediaIndex]);
  return { catalog, details, loaded, external: enrichedExternal, runsLoading, externalLoading, runsError, externalError, indexLoading, indexNotice, connection, referenceRevision, refreshReferences, refreshRuns: refreshRunsAndIndex, refreshExternal, refreshIndex, loadMoreRuns, loadWorkspace };
}
