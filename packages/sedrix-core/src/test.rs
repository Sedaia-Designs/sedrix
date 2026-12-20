//! Shared test utilities, available behind the `testing` feature.

use std::path::{Path, PathBuf};

/// Returns the absolute path of a file in the workspace's `test_fixtures` directory.
///
/// `name` is relative to `test_fixtures` (e.g. `"file_read_test.txt"`). The result does not
/// depend on the working directory or on which package calls it.
pub fn fixture_path(name: impl AsRef<Path>) -> PathBuf {
    // This crate lives at `<workspace>/packages/sedrix-core`.
    let workspace_root = Path::new(env!("CARGO_MANIFEST_DIR"))
        .ancestors()
        .nth(2)
        .expect("sedrix-core should be two levels below the workspace root");

    workspace_root.join("test_fixtures").join(name)
}
