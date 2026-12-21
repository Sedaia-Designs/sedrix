use sedrix_core::add;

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
