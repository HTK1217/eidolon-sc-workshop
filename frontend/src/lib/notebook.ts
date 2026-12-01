/** 工作笔记本的几处上限，和后端 `notebook.py` 的 `MAX_TOPIC`、`MAX_BODY`、`MAX_NOTES` 一致。 */

/** 每位角色最多几条。同主题保存是覆盖，不占新的一条。 */
export const NOTEBOOK_MAX_NOTES = 200;

/** 一条笔记的主题最多几个字。 */
export const NOTEBOOK_MAX_TOPIC = 60;

/** 一条笔记的详细内容最多几个字。 */
export const NOTEBOOK_MAX_BODY = 4000;

/** 这本是不是已经满了：满了仍旧能改已有的条目，只是不能再新建。 */
export function notebookFull(count: number): boolean {
  return count >= NOTEBOOK_MAX_NOTES;
}
