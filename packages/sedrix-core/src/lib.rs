/// Adds two numbers, returning `None` if the result would overflow `u64`.
pub fn add(left: u64, right: u64) -> Option<u64> {
    left.checked_add(right)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn it_works() {
        assert_eq!(add(2, 2), Some(4));
    }

    #[test]
    fn handles_zero() {
        assert_eq!(add(0, 0), Some(0));
    }

    #[test]
    fn max_value_without_overflow() {
        assert_eq!(add(u64::MAX - 1, 1), Some(u64::MAX));
    }

    #[test]
    fn overflow_returns_none() {
        assert_eq!(add(u64::MAX, 1), None);
    }
}
