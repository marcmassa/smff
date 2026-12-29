//! `record!` makes a structure that is written as a dictionary with the names of its fields, in their order.

/// The name of a field, also of one that is a word of Rust.
pub fn named(field: &'static str) -> &'static str {
    field.strip_prefix("r#").unwrap_or(field)
}

/// One that is only written.
macro_rules! told {
    ($(#[$about:meta])* $name:ident { $($(#[$told:meta])* $field:ident: $kind:ty),* $(,)? }) => {
        $(#[$about])*
        #[derive(Clone, Debug, PartialEq)]
        pub struct $name {
            $($(#[$told])* pub $field: $kind),*
        }

        impl $crate::json::Json for $name {
            fn write(&self, out: &mut String) {
                let mut object = $crate::json::Object::new(out);
                $(object.put($crate::record::named(stringify!($field)), &self.$field);)*
                object.end();
            }
        }
    };
}
pub(crate) use told;

/// One that the tests also read back.
macro_rules! record {
    ($(#[$about:meta])* $name:ident { $($(#[$told:meta])* $field:ident: $kind:ty),* $(,)? }) => {
        $crate::record::told! { $(#[$about])* $name { $($(#[$told])* $field: $kind),* } }

        #[cfg(feature = "probe")]
        impl $crate::probe::FromJson for $name {
            fn from_json(value: &$crate::json::Value) -> Result<Self, String> {
                Ok($name { $($field: $crate::probe::field(value, $crate::record::named(stringify!($field)))?),* })
            }
        }
    };
}
pub(crate) use record;
