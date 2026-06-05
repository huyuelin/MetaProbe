import Lake
open Lake DSL

package metaprobe where
  version := v!"0.1.0"

lean_lib MetaProbe where
  roots := #[`MetaProbe]
