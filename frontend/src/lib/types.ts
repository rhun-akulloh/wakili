export type Role = 'client' | 'lawyer'

export interface User {
  id: number
  email: string
  first_name: string
  last_name: string
  phone_number: string
  role: Role
  photo: string | null
  email_verified: boolean
  date_joined: string
  lawyer_profile_id: number | null
  verification_status: 'pending' | 'verified' | 'rejected' | null
}

export interface LegalField {
  id: number
  name: string
  slug: string
}

/** What signed-out visitors get: name, photo, specialities and place only. */
export interface LawyerPreview {
  id: number
  first_name: string
  last_name: string
  photo: string | null
  specialities: LegalField[]
  county: string
  town: string
  is_verified: boolean
  preview: true
}

/** A search result or profile: the full profile when signed in, otherwise a preview. */
export type LawyerListing = Lawyer | LawyerPreview

export const isPreview = (l: LawyerListing): l is LawyerPreview => 'preview' in l && l.preview === true

export interface Lawyer {
  id: number
  user_id: number
  first_name: string
  last_name: string
  photo: string | null
  bio: string
  admission_year: number | null
  years_of_practice: number | null
  specialities: LegalField[]
  practice_areas: LegalField[]
  offers_pro_bono: boolean
  pro_bono_details: string
  county: string
  town: string
  office_address: string
  active_cases_count: number
  average_rating: number | null
  review_count: number
}

export interface OwnLawyerProfile extends Omit<Lawyer, 'specialities' | 'practice_areas'> {
  specialities: number[]
  practice_areas: number[]
  lsk_number: string
  verification_status: 'pending' | 'verified' | 'rejected'
  is_verified: boolean
  rejection_reason: string | null
  verification_requested_at: string | null
  lsk_check_result: '' | 'queued' | 'running' | 'match' | 'barred' | 'inactive' | 'name_mismatch' | 'not_found' | 'needs_review' | 'error'
  verified_at: string | null
}

export interface PublicUser {
  id: number
  first_name: string
  last_name: string
  photo: string | null
  role: Role
}

export type CaseStatus = 'pending' | 'accepted' | 'declined' | 'cancelled' | 'completed'

export interface Case {
  id: number
  client: PublicUser
  lawyer: PublicUser
  subject: string
  description: string
  legal_field: number | null
  status: CaseStatus
  status_note: string
  decline_reason: string
  messaging_open: boolean
  client_rating: { average: number | null; count: number } | null
  my_review_submitted: boolean
  unread_messages: number
  /** Public facts about the advocate on the case, for the panel beside the chat. */
  lawyer_details: {
    profile_id: number
    is_verified: boolean
    specialities: string[]
    county: string
    town: string
    admission_year: number | null
  } | null
  last_message: { body: string; sender: number; created_at: string } | null
  created_at: string
  updated_at: string
  responded_at: string | null
  completed_at: string | null
}

export interface MessageFile {
  id: number
  name: string
  content_type: string
  size_bytes: number
  download_url: string | null
  available: boolean
}

export interface Message {
  id: number
  case: number
  sender: number
  body: string
  document: MessageFile | null
  created_at: string
  read_at: string | null
}

export interface Review {
  id: number
  case: number
  reviewer: number
  reviewer_name: string
  reviewer_role: Role
  reviewee: number
  rating: number
  comment: string
  created_at: string
}

export interface Page<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface Challenge {
  detail: string
  challenge_id: string
  expires_at: string
}

export type NotificationKind = 'request' | 'accepted' | 'declined' | 'cancelled' | 'completed' | 'message' | 'review'

export interface Notification {
  id: number
  kind: NotificationKind
  title: string
  preview: string
  count: number
  case: number | null
  message: number | null
  actor: { id: number; first_name: string; last_name: string; photo: string | null } | null
  created_at: string
  read_at: string | null
}

export interface FolderType {
  id: number
  slug: string
  name: string
  description: string
  icon: string
  is_system: boolean
}

export interface Folder {
  id: number
  name: string
  folder_type: FolderType | null
  is_custom: boolean
  parent_id: number | null
  case_id: number | null
  document_count: number
  hidden: boolean
  children: Folder[]
}

export interface DocumentShareInfo {
  id: number
  case_id: number
  case_subject: string
  shared_with: { id: number; first_name: string; last_name: string }
  created_at: string
}

export interface DocumentItem {
  id: number
  name: string
  folder_id: number
  content_type: string
  size_bytes: number
  is_owner: boolean
  shared_with: DocumentShareInfo[]
  download_url: string
  created_at: string
}

export interface SharedFile {
  id: number
  name: string
  content_type: string
  size_bytes: number
  shared_at: string
  is_new: boolean
  download_url: string
}

/** Files one person shared with me, grouped by case. Only the limited details the chat panel shows. */
export interface SharedGroup {
  person: PublicUser
  details: {
    is_verified?: boolean
    specialities?: string[]
    county?: string
    town?: string
    profile_id?: number
    rating?: { average: number | null; count: number }
  }
  new_count: number
  cases: { id: number; subject: string; documents: SharedFile[] }[]
}

export interface CaseDocument {
  id: number
  name: string
  content_type: string
  size_bytes: number
  shared_by: { id: number; first_name: string; last_name: string }
  is_owner: boolean
  download_url: string
  created_at: string
}
