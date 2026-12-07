# Application baseline import

This repository is the destination for the application baseline. The import is a GitHub-only operation. It must not modify the source repository, production, database, or storage.

The bootstrap checks run on push and pull request. The actual import runs only from the default branch via the Application baseline import workflow, after the destination is verified private. Supply an independently reviewed source main commit and root tree hash. The defaults describe the previously inspected source snapshot, not an assertion of passing application CI. If source main has moved, review and pin the new commit and tree first.

The importer fetches source branches and tags read-only, validates complete ref parity, checks object connectivity and the exact source tree, and prepares a candidate whose tree exactly matches that source revision. It preserves the destination's initial history and the original source history as parents. All source branches and tags are retained under the legacy namespace. It creates new refs atomically, refuses conflicting existing refs, and independently verifies destination refs. The candidate is baseline/import-candidate. Main is not overwritten.

No secrets, database exports or live records belong in this workflow. Git LFS or submodule dependencies stop the import until a separate verified transfer is available. If the built-in GitHub token is not permitted to import workflow files, the operation fails without partial ref updates. Do not bypass the security gate.

After import, review workflow permissions and scheduled operations before enabling them on main. Open a pull request from the candidate; reconcile the retained coverage reports against the exact build and run the full source verification suite. Do not merge a failing candidate. Verify the main tree and provider, state, county, backend, API and sales intelligence integration separately. Git transfer alone cannot prove live database, storage, environment secrets or deployment parity. Preserve these external resources without importing them into Git.
