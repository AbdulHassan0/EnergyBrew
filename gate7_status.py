"""Strict count-only Gate 7 projection and isolated status-branch publisher."""
import argparse
import base64
import json
import os
import re
import subprocess
import tempfile
from pathlib import Path
from evidence_fetch import SENSITIVE, ERROR_CODES, approved_publishers
from gate7_terms import TERMS_ERRORS
from reviewer import BEATS, CRITERIA
from evidence_integrations import ENDPOINTS
from primary_feeds import FEEDS
from gate7_smoke import SMOKE_PAGES

REPO = "AbdulHassan0/EnergyBrew"
REMOTE = "https://github.com/" + REPO + ".git"
REF = "refs/heads/gate7-status"
STATUS_PATH = "status/latest.json"
OUTCOMES = {"worked", "robots_denied", "access_error", "no_facts"}
OMISSIONS = set(ERROR_CODES) | {"unknown_error","no_approved_primary_match",
             "no_drafting_model","excluded_invalid_or_duplicate"}
INTEGRATION_REASONS = set(ERROR_CODES) | {"missing_credentials","missing_contact",
    "invalid_credentials","unapproved_host","invalid_response",None}
CATEGORIES = {"populated","quiet_day","omission","fetch_failure"}


def require(ok):
    if not ok:
        raise ValueError("Unsafe or invalid count-only Gate 7 status")


def run_metadata(env):
    require(env.get("GITHUB_REPOSITORY") == REPO)
    run = env.get("GITHUB_RUN_ID", "")
    sha = env.get("GITHUB_SHA", "")
    require(re.fullmatch(r"[1-9][0-9]*", run) is not None)
    require(re.fullmatch(r"[0-9a-f]{40}", sha) is not None)
    return {"run_url": "https://github.com/" + REPO + "/actions/runs/" + run,
            "head_sha": sha}


def exact(value, keys):
    require(isinstance(value, dict) and set(value) == set(keys))


def count(value):
    require(type(value) is int and 0 <= value <= 10**9)


def counts(value, keys, *, subset=False):
    require(isinstance(value, dict))
    require(set(value) <= set(keys) if subset else set(value) == set(keys))
    for n in value.values():
        count(n)


def validate_status(data):
    """Apply existing sensitive-data check plus strict schema; no arbitrary text."""
    exact(data, {"schema_version","categories","domains","terms_verified","terms_capture",
        "terms_requests","unique_eligible_urls","unique_urls_with_primary",
        "unique_primary_documents","unique_urls_with_facts","approved_primary_share",
        "story_requests","integrations","total_requests","reviewer_scores",
        "category_status","reviewer_verdict","decision","sent","draft_model_calls",
        "reviewer_model_calls","run_url","head_sha","primary_feeds","primary_leads_by_category","primary_feed_requests","commercial","smoke"})
    require(not SENSITIVE.search(json.dumps(data, ensure_ascii=False, allow_nan=False)))
    require(type(data["schema_version"]) is int and data["schema_version"] == 1)
    require(data["sent"] is False)
    for k in ("draft_model_calls","reviewer_model_calls"):
        count(data[k]); require(data[k] == 0)
    require(isinstance(data["run_url"],str) and re.fullmatch(
        r"https://github\.com/AbdulHassan0/EnergyBrew/actions/runs/[1-9][0-9]*", data["run_url"]))
    require(isinstance(data["head_sha"],str) and re.fullmatch(r"[0-9a-f]{40}",data["head_sha"]))
    hosts = {h for h,g in approved_publishers().items() if g["owner_confirmation"]=="confirmed"}
    exact(data["categories"], BEATS)
    for row in data["categories"].values():
        exact(row, {"collected","eligible","approved_primary","facts","omission_reasons"})
        for k in ("collected","eligible","approved_primary","facts"): count(row[k])
        require(row["collected"] >= row["eligible"] >= row["approved_primary"] >= row["facts"])
        counts(row["omission_reasons"], OMISSIONS, subset=True)
    exact(data["domains"], hosts)
    exact(data["terms_verified"], hosts)
    exact(data["terms_capture"], hosts)
    for host in hosts:
        counts(data["domains"][host], OUTCOMES)
        verified = data["terms_verified"][host]
        require(type(verified) is bool)
        row = data["terms_capture"][host]
        exact(row, {"status","reason","source","requests"})
        count(row["requests"])
        require(row["status"] == ("verified" if verified else "blocked"))
        require(row["reason"] in TERMS_ERRORS and (row["reason"] == "verified") == verified)
        require(row["source"] in ("runtime","override","none"))
        if row["source"] != "runtime": require(row["requests"] == 0)
    for k in ("terms_requests","unique_eligible_urls","unique_urls_with_primary",
              "unique_primary_documents","unique_urls_with_facts","total_requests"):
        count(data[k])
    require(data["terms_requests"] == sum(r["requests"] for r in data["terms_capture"].values()))
    require(data["unique_eligible_urls"] >= data["unique_urls_with_primary"] >= data["unique_urls_with_facts"])
    require(data["unique_primary_documents"] <= data["unique_urls_with_primary"])
    share = data["approved_primary_share"]
    expected = (data["unique_urls_with_primary"]/data["unique_eligible_urls"]
                if data["unique_eligible_urls"] else None)
    require((share is None if expected is None else type(share) in (int,float) and share==expected))
    counts(data["story_requests"], hosts, subset=True)
    exact(data["integrations"], ENDPOINTS)
    for row in data["integrations"].values():
        exact(row, {"status","reason","rows","requests"})
        count(row["rows"]); count(row["requests"])
        require(row["status"] in OUTCOMES | {"omission","unavailable"})
        require(row["reason"] in INTEGRATION_REASONS)
        if row["status"]=="unavailable":
            require(row["reason"] in ("missing_credentials","missing_contact")
                    and row["rows"]==row["requests"]==0)
    count(data["primary_feed_requests"])
    counts(data["primary_leads_by_category"], BEATS)
    exact(data["commercial"], BEATS)
    for row in data["commercial"].values():
        counts(row, {"attempted","with_facts"})
        require(row["with_facts"]<=row["attempted"])
    exact(data["primary_feeds"], FEEDS if data["primary_feeds"] else ())
    for row in data["primary_feeds"].values():
        exact(row, {"status","reason","leads","requests"})
        count(row["leads"]); count(row["requests"])
        require(row["status"] in {"blocked","worked","no_facts","access_error"})
        require(row["reason"] in INTEGRATION_REASONS)
    require(data["primary_feed_requests"]==sum(r["requests"] for r in data["primary_feeds"].values()))
    require(sum(data["primary_leads_by_category"].values())==sum(r["leads"] for r in data["primary_feeds"].values()))
    exact(data["smoke"], SMOKE_PAGES if data["smoke"] else ())
    for row in data["smoke"].values():
        exact(row, {"status","reason","facts","units_preserved","requests"})
        count(row["facts"]); count(row["requests"])
        require(row["status"] in {"blocked","available","no_facts","access_error"})
        require(row["reason"] in INTEGRATION_REASONS | {"unknown_error"})
        if row["status"]=="available":
            require(row["facts"]>0 and type(row["units_preserved"]) is bool and row["reason"] is None)
        else:
            require(row["facts"]==0 and row["units_preserved"] is None)
    require(data["total_requests"] == data["primary_feed_requests"] + sum(data["story_requests"].values()) +
            sum(r["requests"] for r in data["integrations"].values()) +
            sum(r["requests"] for r in data["smoke"].values()))
    counts(data["reviewer_scores"], CRITERIA)
    require(all(1 <= n <= 5 for n in data["reviewer_scores"].values()))
    exact(data["category_status"], BEATS)
    require(all(s in CATEGORIES for s in data["category_status"].values()))
    require(data["reviewer_verdict"] in ("approve","revise"))
    require(data["decision"] in ("skip","block"))
    return data


def verify_request(env):
    """A push must be a single-purpose request commit naming its parent."""
    require(env.get("GITHUB_REF")=="refs/heads/main")
    if env.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        return
    require(env.get("GITHUB_EVENT_NAME") == "push")
    sha = run_metadata(env)["head_sha"]
    git = lambda *args: subprocess.check_output(["git",*args],text=True).strip()
    require(git("rev-parse","HEAD") == sha)
    parent = git("rev-parse","HEAD^")
    require(git("diff-tree","--no-commit-id","--name-only","-r","HEAD").splitlines()
            == ["ops/gate7-run-request.txt"])
    request = Path("ops/gate7-run-request.txt").read_text(encoding="utf-8")
    require(re.fullmatch(r"utc=[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z\nhead_sha="+parent+r"\n", request))


def git_call(cwd, *args, data=None, env=None):
    # Never print command arguments, remote stderr or authentication headers.
    result = subprocess.run(["git",*args],cwd=cwd,input=data,stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE,env=env,check=False)
    if result.returncode:
        raise RuntimeError("Gate 7 isolated Git operation failed")
    return result.stdout.decode("utf-8").strip()


def build_status_commit(directory, data):
    """Construct a parentless tree containing only the validated status blob."""
    validate_status(data)
    git_call(directory,"init","-q")
    blob = git_call(directory,"hash-object","-w","--stdin",
                    data=(json.dumps(data,indent=2,allow_nan=False)+"\n").encode())
    child = git_call(directory,"mktree",data=f"100644 blob {blob}\tlatest.json\n".encode())
    tree = git_call(directory,"mktree",data=f"040000 tree {child}\tstatus\n".encode())
    commit = git_call(directory,"-c","user.name=EnergyBrew Gate 7",
                      "-c","user.email=energybrew-bot@users.noreply.github.com",
                      "commit-tree",tree,"-m","Update count-only Gate 7 status")
    require(git_call(directory,"ls-tree","-r","--name-only",commit)==STATUS_PATH)
    require(git_call(directory,"rev-list","--parents","-n","1",commit)==commit)
    return commit


def publish_status(data, env):
    validate_status(data)
    exact(data['primary_feeds'],FEEDS)
    exact(data['smoke'],SMOKE_PAGES)
    require(all(data[k]==v for k,v in run_metadata(env).items()))
    require(env.get("GITHUB_REF")=="refs/heads/main")
    require(env.get("GITHUB_WORKFLOW_REF")==REPO+"/.github/workflows/live-evidence-preview.yml@refs/heads/main")
    require(env.get("GITHUB_EVENT_NAME") in ("push","workflow_dispatch"))
    require(not any(env.get(k) for k in ("DRAFT_MODEL","REVIEWER_MODEL","OPENAI_API_KEY")))
    token=env.get("GATE7_PUSH_TOKEN")
    require(isinstance(token,str) and bool(token))
    # Explicit URL/ref only, no repository checkout, no existing worktree,
    # no staging of runner files. Token is scoped to these Git calls.
    auth=base64.b64encode(("x-access-token:"+token).encode()).decode()
    git_env={**os.environ,"GIT_CONFIG_COUNT":"1","GIT_CONFIG_KEY_0":"http.https://github.com/.extraheader",
             "GIT_CONFIG_VALUE_0":"AUTHORIZATION: basic "+auth,"GIT_TERMINAL_PROMPT":"0"}
    git_env.pop("GATE7_PUSH_TOKEN",None)
    with tempfile.TemporaryDirectory() as tmp:
        commit=build_status_commit(tmp,data)
        remote=git_call(tmp,"ls-remote","--refs",REMOTE,REF,env=git_env)
        old=""
        if remote:
            parts=remote.split()
            require(len(parts)==2 and parts[1]==REF and re.fullmatch(r"[0-9a-f]{40}",parts[0]))
            old=parts[0]
        git_call(tmp,"push","--force-with-lease="+REF+":"+old,REMOTE,commit+":"+REF,env=git_env)


def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=("validate-request","publish"))
    p.add_argument("--status",type=Path)
    a=p.parse_args()
    if a.action=="validate-request":
        verify_request(os.environ)
    else:
        require(a.status is not None)
        publish_status(json.loads(a.status.read_text(encoding="utf-8")),os.environ)

if __name__=="__main__":
    main()
