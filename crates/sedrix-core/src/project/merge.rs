//! Merges the settings from several files, key by key.

use crate::project::warning::SettingsWarning;
use toml::{Table, Value};

/// Keys whose tables are a single value, so merging two of them would mix their contents.
const WHOLE_KEYS: [&str; 2] = ["readme", "license"];

/// Writes `over` onto `base`. Nested tables merge, except [`WHOLE_KEYS`]; any other
/// value is replaced.
///
/// Each replaced value is added to `warnings`. `prefix` is the dotted path of the
/// tables being merged, such as `daemon.`, and is empty at the root.
pub(crate) fn overlay(
    base: &mut Table,
    over: Table,
    prefix: &str,
    warnings: &mut Vec<SettingsWarning>,
) {
    for (key, value) in over {
        let path = format!("{prefix}{key}");
        match (base.get_mut(&key), value) {
            (Some(Value::Table(base)), Value::Table(over))
                if !WHOLE_KEYS.contains(&path.as_str()) =>
            {
                overlay(base, over, &format!("{path}."), warnings);
            }
            (existing, value) => {
                if existing.is_some() {
                    warnings.push(SettingsWarning::Overridden { key: path });
                }
                base.insert(key, value);
            }
        }
    }
}
