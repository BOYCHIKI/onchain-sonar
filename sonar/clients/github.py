"""Klien GitHub REST (v3). Token opsional (tanpa token: 60 req/jam; dengan token: 5000/jam). ETag dipakai
agar respons 304 tidak menghabiskan kuota.

Docs:
- Daftar PR:      GET /repos/{owner}/{repo}/pulls?state=all&sort=created&direction=desc
  https://docs.github.com/en/rest/pulls/pulls#list-pull-requests
- File di PR:     GET /repos/{owner}/{repo}/pulls/{n}/files  (field filename, status, patch)
  https://docs.github.com/en/rest/pulls/pulls#list-pull-requests-files
- Daftar commit:  GET /repos/{owner}/{repo}/commits?path=..&since=..
  https://docs.github.com/en/rest/commits/commits#list-commits
- Detail commit:  GET /repos/{owner}/{repo}/commits/{sha}  (files[] dengan patch)
  https://docs.github.com/en/rest/commits/commits#get-a-commit
- Rate limit:     https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api
Header: Accept: application/vnd.github+json, X-GitHub-Api-Version: 2022-11-28
"""
from ..net import Http

API = "https://api.github.com"


class GitHubClient:
    def __init__(self, token="", http=None, etag_store=None):
        self.token = token
        self.http = http or Http(min_interval=0.5)
        self.etags = etag_store if etag_store is not None else {}

    def _get(self, path, params=None):
        h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if self.token:
            h["Authorization"] = f"Bearer {self.token}"
        url = API + path
        key = url + repr(sorted((params or {}).items()))
        if key in self.etags:
            h["If-None-Match"] = self.etags[key][0]
        r = self.http.get(url, params=params, headers=h)
        if r.status == 304:
            return self.etags[key][1], True
        if r.headers.get("etag"):
            self.etags[key] = (r.headers["etag"], r.data)
        return r.data, False

    def list_pulls(self, repo, per_page=20):
        return self._get(f"/repos/{repo}/pulls", {"state": "all", "sort": "created", "direction": "desc",
                                                  "per_page": per_page})[0] or []

    def pull_files(self, repo, number):
        return self._get(f"/repos/{repo}/pulls/{number}/files", {"per_page": 100})[0] or []

    def list_commits(self, repo, path=None, per_page=20):
        p = {"per_page": per_page}
        if path:
            p["path"] = path
        return self._get(f"/repos/{repo}/commits", p)[0] or []

    def get_commit(self, repo, sha):
        return self._get(f"/repos/{repo}/commits/{sha}")[0] or {}
