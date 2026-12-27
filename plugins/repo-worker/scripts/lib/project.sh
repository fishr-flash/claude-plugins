# shellcheck shell=bash
# Лейблы и связанный проект нового репозитория. Подключается через source
# после preflight.sh.

# Название|цвет|описание.
REPOSITORY_LABELS=(
  "feature|1D76DB|Новая возможность"
  "bug|D73A4A|Ошибка"
  "docs|0075CA|Документация"
  "maintenance|BFD4F2|Рефакторинг, зависимости, настройка, CI"
  "research|D4C5F9|Исследование без обязательного результата в коде"
  "blocked|E4E669|Нельзя продолжать, причина указана в задаче"
)

# configure_labels: заменяет стандартные лейблы набором. 0 — успех, 1 — сбой, при
# котором часть изменений могла примениться.
configure_labels() {
  local line_break=$'\n'
  local repo="repos/${REPO_URL#https://github.com/}"
  local label rest name color
  STEP_REASON="labels_incomplete"

  STEP_MESSAGE="Could not read the default labels"
  github_request "(^|$line_break)labels_count=[0-9]+($line_break|\$)" \
    "$repo/labels?per_page=100" \
    --jq '"labels_count=\(length)", (.[] | "label=\(.name | @uri)")' || return 1

  STEP_MESSAGE="Could not delete the default labels"
  rest="$REQUEST_OUTPUT$line_break"
  while [ -n "$rest" ]; do
    label=${rest%%"$line_break"*}
    rest=${rest#*"$line_break"}
    case "$label" in
      label=*) github_request '^' --method DELETE "$repo/labels/${label#label=}" --silent || return 1 ;;
    esac
  done

  STEP_MESSAGE="Could not create the project labels"
  for label in "${REPOSITORY_LABELS[@]}"; do
    name=${label%%|*}
    rest=${label#*|}
    color=${rest%%|*}
    github_request "(^|$line_break)label_created=" --method POST "$repo/labels" \
      -f name="$name" -f color="$color" -f description="${rest#*|}" \
      --jq '"label_created=\(.name)"' || return 1
  done

  STEP_REASON=""
  STEP_MESSAGE=""
  return 0
}

# create_project: создаёт приватный проект, связанный с репозиторием. 0 — создан,
# 1 — достоверно не создан, 2 — неизвестно или создан не приватным.
# При подтверждённом создании заполняет PROJECT_ID и PROJECT_URL.
create_project() {
  local line_break=$'\n'
  local id_pattern='^[A-Za-z0-9_=-]+$'
  local pattern="(^|$line_break)project_id=([A-Za-z0-9_=-]+) project_url=(https://github[.]com/(users|orgs)/[A-Za-z0-9_-]+/projects/[0-9]+) project_public=(true|false)($line_break|\$)"
  STEP_REASON="project_not_created"

  if ! [[ $REPO_ID =~ $id_pattern ]] || ! [[ $OWNER_ID =~ $id_pattern ]]; then
    STEP_MESSAGE="GitHub did not report the repository and owner identifiers"
    return 1
  fi

  # shellcheck disable=SC2016 # Переменные GraphQL, а не Bash.
  github_request "$pattern" graphql \
    -f query='mutation($owner:ID!,$repository:ID!,$title:String!){createProjectV2(input:{ownerId:$owner,repositoryId:$repository,title:$title}){projectV2{id url public}}}' \
    -f owner="$OWNER_ID" -f repository="$REPO_ID" -f title="$REPO_NAME" \
    --jq '.data.createProjectV2.projectV2 | "project_id=\(.id) project_url=\(.url) project_public=\(.public)"'
  case "$?" in
    0) ;;
    1)
      STEP_MESSAGE="GitHub rejected creating the linked project"
      return 1
      ;;
    *)
      STEP_REASON="project_unconfirmed"
      STEP_MESSAGE="GitHub did not confirm creating the linked project"
      return 2
      ;;
  esac

  PROJECT_ID=${BASH_REMATCH[2]}
  PROJECT_URL=${BASH_REMATCH[3]}
  if [ "${BASH_REMATCH[5]}" != "false" ]; then
    STEP_REASON="project_unconfirmed"
    STEP_MESSAGE="The created project is not private"
    return 2
  fi
  STEP_REASON=""
  STEP_MESSAGE=""
  return 0
}

# configure_project: статусы, доска и поля. 0 — успех, 1 — сбой, при котором часть изменений
# могла примениться.
configure_project() {
  local line_break=$'\n'
  local id='([A-Za-z0-9_=-]+)'
  local start="(^|$line_break)" end="($line_break|\$)"
  STEP_REASON="project_incomplete"

  STEP_MESSAGE="The default statuses or view of the project are not found"
  # shellcheck disable=SC2016
  github_request "${start}status_id=$id todo_id=$id progress_id=$id done_id=$id view_id=$id$end" \
    graphql \
    -f query='query($project:ID!){node(id:$project){... on ProjectV2{field(name:"Status"){... on ProjectV2SingleSelectField{id options{id name}}} views(first:1){nodes{id}}}}}' \
    -f project="$PROJECT_ID" \
    --jq '.data.node | . as $node | def option($name): [$node.field.options[] | select(.name == $name) | .id][0] // ""; "status_id=\(.field.id) todo_id=\(option("Todo")) progress_id=\(option("In Progress")) done_id=\(option("Done")) view_id=\(.views.nodes[0].id // "")"' \
    || return 1

  # Встроенные автоматизации привязаны к идентификаторам стандартных вариантов.
  STEP_MESSAGE="Could not configure the statuses and the board of the project"
  # shellcheck disable=SC2016
  github_request "${start}statuses=Backlog[|]Ready[|]In progress[|]Done view=BOARD_LAYOUT$end" \
    graphql \
    -f query='mutation($field:ID!,$todo:String!,$progress:String!,$done:String!,$view:ID!){status:updateProjectV2Field(input:{fieldId:$field,singleSelectOptions:[{id:$todo,name:"Backlog",color:GRAY,description:""},{name:"Ready",color:BLUE,description:""},{id:$progress,name:"In progress",color:YELLOW,description:""},{id:$done,name:"Done",color:GREEN,description:""}]}){projectV2Field{... on ProjectV2SingleSelectField{options{name}}}} board:updateProjectV2View(input:{viewId:$view,name:"Board",layout:BOARD_LAYOUT}){projectV2View{layout}}}' \
    -f field="${BASH_REMATCH[2]}" -f todo="${BASH_REMATCH[3]}" \
    -f progress="${BASH_REMATCH[4]}" -f done="${BASH_REMATCH[5]}" \
    -f view="${BASH_REMATCH[6]}" \
    --jq '.data | "statuses=\([.status.projectV2Field.options[].name] | join("|")) view=\(.board.projectV2View.layout)"' \
    || return 1

  STEP_MESSAGE="Could not create the Priority and Size fields of the project"
  # shellcheck disable=SC2016
  github_request "${start}Priority=P0[|]P1[|]P2 Size=XS[|]S[|]M[|]L[|]XL$end" \
    graphql \
    -f query='mutation($project:ID!){priority:createProjectV2Field(input:{projectId:$project,dataType:SINGLE_SELECT,name:"Priority",singleSelectOptions:[{name:"P0",color:RED,description:""},{name:"P1",color:ORANGE,description:""},{name:"P2",color:YELLOW,description:""}]}){projectV2Field{... on ProjectV2SingleSelectField{options{name}}}} size:createProjectV2Field(input:{projectId:$project,dataType:SINGLE_SELECT,name:"Size",singleSelectOptions:[{name:"XS",color:GREEN,description:""},{name:"S",color:PURPLE,description:""},{name:"M",color:RED,description:""},{name:"L",color:YELLOW,description:""},{name:"XL",color:PINK,description:""}]}){projectV2Field{... on ProjectV2SingleSelectField{options{name}}}}}' \
    -f project="$PROJECT_ID" \
    --jq 'def names: [.projectV2Field.options[].name] | join("|"); .data | "Priority=\(.priority | names) Size=\(.size | names)"' \
    || return 1

  STEP_REASON=""
  STEP_MESSAGE=""
  return 0
}
