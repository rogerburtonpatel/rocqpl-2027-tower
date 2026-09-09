(* HUMAN: This file was created by an AI to reproduce a known failure, but all
proof text is originally human written. *)

(* A second [coinduction] inside the first is rejected by both libraries: once
   the chain variable is introduced the conclusion is no longer a [gfp], so
   there is nothing to start a second proof on. Only the message differs.

   Released library:

     Error:
     In environment
     A : Type
     b : mon (A -> Prop)
     R : Chain b
     H : forall x : A, `R x
     Unable to unify "forall x : Chain ?M569, ?M570 `x" with "A".

   Rewritten library:

     Error: Tactic failure:
     [coinduction] no greatest fixpoint in the conclusion (level 1).

   The released message reports a unification failure in terms the user never
   wrote: two metavariables and the library's internal [Chain] type. It names
   neither [coinduction] nor the reason.

   This file uses [Fail], so it compiles against either library.  Loadpaths
   are in this directory's README. *)

From Coinduction Require Import all.
Import CoindNotations.

Section Nested.
  Variable A : Type.
  Variable b : mon (A -> Prop).

  Goal forall x, gfp b x.
    coinduction R H.
    Fail coinduction R2 H2.
  Abort.
End Nested.
