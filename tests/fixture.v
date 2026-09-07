(* a comment *)
Definition two : nat := 2.

Lemma easy : 1 = 1.
Proof.
  reflexivity.
Qed.

Ltac boom := auto.
