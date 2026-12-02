/** 公告板的几处上限，和后端 `bulletin.py` 的 `MAX_TOPIC`、`MAX_BODY`、`MAX_NOTES` 一致。 */

/** 公告板最多几条。同主题保存是覆盖，不占新的一条。 */
export const BULLETIN_MAX_NOTES = 200;

/** 一条公告的主题最多几个字。 */
export const BULLETIN_MAX_TOPIC = 60;

/** 一条公告的内容最多几个字。 */
export const BULLETIN_MAX_BODY = 4000;

/** 公告板是不是已经满了：满了仍旧能改已有的条目，只是不能再新建。 */
export function bulletinFull(count: number): boolean {
  return count >= BULLETIN_MAX_NOTES;
}
