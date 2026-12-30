/- 选用的反向核对。一个可见事件对应多个内部动作。按完整状态去重，保留具有
   相同观察但内部不同的后继。观察只用于匹配，不能改变模型中的转移。 -/
namespace InvariantSearch.Alternatives

variable {S : Type}

abbrev Row := List Nat
abbrev Entry := List Nat × Row

def unique [DecidableEq S] (xs : List S) : List S :=
  xs.foldl (fun acc x => if x ∈ acc then acc else x :: acc) []

theorem mem_unique [DecidableEq S] (x : S) (xs : List S) :
    x ∈ unique xs ↔ x ∈ xs := by
  suffices h : ∀ seed : List S,
      x ∈ xs.foldl (fun acc y => if y ∈ acc then acc else y :: acc) seed ↔
      x ∈ seed ∨ x ∈ xs by simpa [unique] using h []
  induction xs with
  | nil => simp
  | cons y ys ih =>
    intro seed
    rw [List.foldl_cons, ih]
    split <;> simp only [List.mem_cons] <;> grind

def successors [DecidableEq S] (m : Model S) (front : List S) (ids : List Nat) : List S :=
  unique (front.flatMap fun s => ids.filterMap (follow m s))

def narrow (view : S → Row) (xs : List S) (row : Row) :=
  xs.filter fun t => view t == row

def consistent (m : Model S) (view : S → Row) : S → List Entry → S → Prop
  | s, [], t => s = t
  | s, (ids, row) :: rest, t =>
    ∃ i ∈ ids, ∃ u, follow m s i = some u ∧ view u = row ∧ consistent m view u rest t

def advance [DecidableEq S] (m : Model S) (view : S → Row)
    (front : List S) (e : Entry) :=
  narrow view (successors m front e.1) e.2

-- 精确到整个前缀。没有预算截断时，可保留的状态恰好来自一条连贯的内部历史。
theorem survives_iff [DecidableEq S] (m : Model S) (view : S → Row) (front : List S)
    (rows : List Entry) (t : S) :
    t ∈ rows.foldl (advance m view) front ↔ ∃ s ∈ front, consistent m view s rows t := by
  induction rows generalizing front with
  | nil => simp [consistent]
  | cons e rest ih =>
    obtain ⟨ids, row⟩ := e
    rw [List.foldl_cons, ih]
    simp only [advance, narrow, List.mem_filter, successors, mem_unique, List.mem_flatMap,
               List.mem_filterMap, beq_iff_eq, consistent]
    constructor
    · rintro ⟨u, ⟨⟨s, hs, i, hi, tr⟩, hu⟩, tail⟩
      exact ⟨s, hs, i, hi, u, tr, hu, tail⟩
    · rintro ⟨s, hs, i, hi, u, tr, hu, tail⟩
      exact ⟨u, ⟨⟨s, hs, i, hi, tr⟩, hu⟩, tail⟩

structure Alignment where
  status : String
  counts : List Nat
  expected : List Row
  deriving Lean.ToJson

-- 超预算时不裁剪分支。计数为零之前的各行均来自仍可行的前缀。
def explain [DecidableEq S] (m : Model S) (view : S → Row)
    (initial : Row) (entries : List Entry) (limit maxStates : Nat) : Alignment := Id.run do
  if view m.initial != initial then return ⟨"mismatch", [], [view m.initial]⟩
  let mut front := [m.initial]
  let mut counts := [1]
  let mut attempts := 0
  for (ids,row) in entries do
    attempts := attempts + ids.length * front.length
    if attempts > limit then return ⟨"inconclusive", counts.reverse, []⟩
    let options := successors m front ids
    if options.length > maxStates then return ⟨"inconclusive", counts.reverse, []⟩
    if options.isEmpty then return ⟨"rejected", counts.reverse, []⟩
    front := narrow view options row
    if front.isEmpty then return ⟨"mismatch", counts.reverse, unique (options.map view)⟩
    counts := front.length :: counts
  return ⟨"matched", counts.reverse, []⟩

abbrev Sample := List String × List Row
abbrev Choices := List (String × List String)

def explainAll [DecidableEq S] (m : Model S) (view : S → Row) (b : Limits)
    (choices : Choices) (samples : List Sample) : List Alignment :=
  let ids := fun label =>
    let names := (choices.lookup label).getD [label]
    names.map fun name => m.labels.idxOf name
  samples.map fun (events,rows) =>
    match rows with
    | [] => ⟨"invalid", [], []⟩
    | initial :: steps =>
      if events.length != steps.length then ⟨"invalid", [], []⟩
      else explain m view initial ((events.map ids).zip steps) b.attempts b.states

#print axioms mem_unique
#print axioms survives_iff
end InvariantSearch.Alternatives
