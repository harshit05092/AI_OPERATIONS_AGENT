import requests
from langchain_core.tools import tool
from dotenv import load_dotenv
from datetime import datetime, timezone
import os

load_dotenv()

# grabbing the token if it's there, otherwise just going anonymous
HEADERS = {
    "Accept": "application/vnd.github.v3+json",
    "Authorization": f"Bearer {os.getenv('GITHUB_TOKEN')}" if os.getenv("GITHUB_TOKEN") else None
}

def _make_github_request(url: str, params: dict = None):
    # wrapper to handle timeouts and error codes
    # so we don't have to copy-paste this logic everywhere
    try:
        response = requests.get(url, headers=HEADERS, params=params, timeout=10)
        
        if response.status_code == 200:
            return response.json()
        elif response.status_code == 404:
            # simple 404 means nothing found, not necessarily an error
            return None  
        else:
            return {"error": f"API Error {response.status_code}: {response.text}"}
            
    except requests.exceptions.Timeout:
        return {"error": "Request timed out"}
    except Exception as e:
        return {"error": f"Connection failed: {str(e)}"}


def check_system_status():
    """
    Checks the real-time operational status of GitHub services.
    Use this tool FIRST to verify if an outage is causing errors.
    """
    # hitting the public status page directly.
    # intentionally not using the helper or auth headers here to avoid leaking tokens.
    status_url = "https://www.githubstatus.com/api/v2/status.json"
    
    try:
        # keeping this short, if it takes >3s something is definitely wrong
        response = requests.get(status_url, timeout=3)
        
        if response.status_code != 200:
            return {
                "status": "error", 
                "message": f"Status API unreachable (Code: {response.status_code})"
            }
            
        data = response.json()
        
        # safely grabbing these fields since api structures can change
        status_data = data.get("status", {})
        indicator = status_data.get("indicator", "unknown")
        description = status_data.get("description", "No status description available")
        
        # normalizing this to simple terms for the LLM
        is_operational = (indicator == "none")
        
        return {
            "status": "online" if is_operational else "issues",
            "indicator": indicator,
            "message": description,
            "timestamp": data.get("page", {}).get("updated_at")
        }

    except requests.exceptions.Timeout:
        return {"status": "error", "message": "Status check timed out (System might be down)"}
    except Exception as e:
        return {"status": "error", "message": f"Check failed: {str(e)}"}



def get_critical_issues(repo_name: str):
    """
    Scans for critical issues and includes a short description.
    """
    base_url = f"https://api.github.com/repos/{repo_name}/issues"
    
    # only grab open bugs to save bandwidth
    params = {
        "state": "open",
        "labels": "bug",
        "per_page": 100,
        "page": 1
    }
    
    # just a list of scary words that imply we need to fix this asap
    priority_keywords = ["critical", "urgent", "blocker", "severe", "high priority", "p0", "crash"]
    
    all_critical_issues = []
    total_scanned = 0
    max_pages = 3 
    
    # print(f"Scanning {repo_name} for critical issues...")
    
    try:
        # manual pagination loop 
        while params["page"] <= max_pages:
            response = requests.get(base_url, headers=HEADERS, params=params, timeout=10)
            
            if response.status_code != 200:
                return {"error": f"API Error: {response.status_code}"}
            
            page_data = response.json()
            if not page_data:
                # ran out of issues to check
                break
            
            # tracking this to know if we even looked at anything
            total_scanned += len(page_data)
            
            for issue in page_data:
                labels = [l["name"].lower() for l in issue.get("labels", [])]
                title = issue.get("title", "").lower()
                
                # checking if any of our scary keywords are in the title or labels
                is_critical = any(k in l for l in labels for k in priority_keywords) or \
                              any(k in title for k in priority_keywords)
                
                if is_critical:
                    # just grabbing the first chunk of text so we don't blow up the context window
                    raw_body = issue.get("body") or "" 
                    short_desc = raw_body[:500].replace("\n", " ") + "..." if len(raw_body) > 500 else raw_body.replace("\n", " ")
                    
                    all_critical_issues.append({
                        "id": issue["number"],
                        "title": issue["title"],
                        "url": issue["html_url"],
                        "labels": [l["name"] for l in issue.get("labels", [])],
                        "description": short_desc 
                    })
            
            params["page"] += 1

        return {
            "repo": repo_name,
            "status": "success",
            "total_scanned": total_scanned,
            "critical_count": len(all_critical_issues),
            "critical_issues": all_critical_issues[:20] # capping this at 20 so the prompt doesn't get too heavy
        }

    except Exception as e:
        return {"error": str(e)}


def check_repo_health(repo_name: str):
    """
    Checks if a repository is active or abandoned.
    Returns the last commit date and a health status based on activity.
    """
    url = f"https://api.github.com/repos/{repo_name}/commits"
    
    # only asking for 1 commit because that's all we need to check the date
    data = _make_github_request(url, params={"per_page": 1})

    # checking if the helper threw an error back at us
    if isinstance(data, dict) and "error" in data: 
        return data
        
    # this usually happens if the repo is private or just doesn't exist
    if data is None:
        return {
            "status": "error", 
            "message": f"Repository '{repo_name}' not found. It might be private (check GITHUB_TOKEN) or not exist."
        }

    # edge case: repo exists but is completely empty
    if isinstance(data, list) and len(data) == 0:
        return {"status": "empty", "message": "Repository exists but has no commits."}

    try:
        # drilling down into the nested json mess GitHub returns
        last_commit_date_str = data[0]["commit"]["author"]["date"]
        
        # python's iso parser can be picky about the Z, so we replace it with +00:00
        last_commit_date = datetime.fromisoformat(last_commit_date_str.replace("Z", "+00:00"))
        
        days_ago = (datetime.now(timezone.utc) - last_commit_date).days
        
        # simple heuristic: older than a year = dead project
        status = "healthy"
        if days_ago > 365:
            status = "abandoned"
        elif days_ago > 90:
            status = "stale"
            
        return {
            "status": status,
            "days_since_last_commit": days_ago,
            "last_commit_date": last_commit_date_str[:10],
            "message": f"Repo is {status}. Last commit was {days_ago} days ago."
        }

    except (KeyError, IndexError, ValueError) as e:
        # if the api shape changes, this will save us
        return {"error": f"Failed to parse commit data: {str(e)}"}
    except Exception as e:
        return {"error": str(e)}
        

def check_security_policy(repo_name: str):
    """
    Checks if the repository has a defined Security Policy (SECURITY.md).
    This indicates if the maintainers have a process for handling vulnerability reports.
    """
    # using the community profile endpoint which aggregates license and file info
    url = f"https://api.github.com/repos/{repo_name}/community/profile"
    
    data = _make_github_request(url)

    if isinstance(data, dict) and "error" in data:
        return data
    
    if not data:
        return {"policy_status": "Unknown", "audit_score": 0, "message": "No community profile found."}

    files = data.get("files", {})
    
    # github uses 'security_note' key for SECURITY.md
    has_security = files.get("security_note") is not None
    
    license_info = files.get("license") or {}
    license_name = license_info.get("name", "None")

    return {
        "security_policy": "Present" if has_security else "Missing",
        "license": license_name,
        # arbitrary scoring, but gives the agent a quick way to judge quality
        "audit_score": 100 if (has_security and license_name != "None") else 50,
        "message": f"Security Policy is {'Present' if has_security else 'Missing'}. License: {license_name}"
    }

# import json

# def run_full_diagnostics(target_repo: str = "facebook/react"):
#     """
#     Runs a manual test of all tools against a specific target.
#     Useful for debugging before running the Agent.
#     """
#     print(f"\n🚀 STARTING DIAGNOSTIC SUITE FOR: [ {target_repo} ]\n" + "="*50)

#     print(f"\n📡 [1] Testing 'check_system_status'...")
#     try:
#         status = check_system_status()
#         print(json.dumps(status, indent=2))
#     except Exception as e:
#         print(f"Failed: {e}")

#     print(f"\n[2] Testing 'check_repo_health'...")
#     try:
#         health = check_repo_health(target_repo)
#         print(json.dumps(health, indent=2))
#     except Exception as e:
#         print(f"Failed: {e}")

#     print(f"\n🛡️ [3] Testing 'check_security_policy'...")
#     try:
#         security = check_security_policy(target_repo)
#         print(json.dumps(security, indent=2))
#     except Exception as e:
#         print(f"Failed: {e}")

#     print(f"\n [4] Testing 'get_critical_issues' (This takes a moment)...")
#     try:
#         issues = get_critical_issues(target_repo)
#         if "critical_issues" in issues:
#             print(f"Status: {issues.get('status')}")
#             print(f"Total Scanned: {issues.get('total_scanned')}")
#             print(f" Critical Found: {issues.get('critical_count')}")
#             if issues['critical_issues']:
#                 print(f" Example Issue: {issues['critical_issues'][0]['title']}")
#         else:
#             print(json.dumps(issues, indent=2))
#     except Exception as e:
#         print(f" Failed: {e}")

#     print("\n" + "="*50 + "\n DIAGNOSTICS COMPLETE")

# if __name__ == "__main__":
#     # testing with a repo that I know has some activity
#     run_full_diagnostics("adenhq/hive")